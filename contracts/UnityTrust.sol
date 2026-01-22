// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title Unity TRUST
 * @author Unity Trust Foundation
 * @notice A document registry contract for storing IPFS hashes of legal documents
 * @dev ERC-721 NFT with document categorization, zkSNARK verification support,
 *      and LayerZero cross-chain compatibility
 *
 * AUDIT NOTES:
 * - Uses OpenZeppelin v5.0 contracts for battle-tested security
 * - Role-based access control for document filing
 * - Immutable document records once filed (append-only)
 * - Events emitted for all state changes
 */

import "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import "@openzeppelin/contracts/token/ERC721/extensions/ERC721Burnable.sol";
import "@openzeppelin/contracts/token/ERC721/extensions/ERC721URIStorage.sol";
import "@openzeppelin/contracts/token/ERC721/extensions/ERC721Enumerable.sol";
import "@openzeppelin/contracts/access/AccessControl.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import "@openzeppelin/contracts/utils/Pausable.sol";

/**
 * @title IZkVerifier
 * @notice Interface for zkSNARK proof verification
 * @dev Implement this interface with your specific circuit verifier
 */
interface IZkVerifier {
    function verifyProof(
        uint256[2] calldata _pA,
        uint256[2][2] calldata _pB,
        uint256[2] calldata _pC,
        uint256[] calldata _pubSignals
    ) external view returns (bool);
}

/**
 * @title ILayerZeroEndpoint
 * @notice Interface for LayerZero cross-chain messaging
 */
interface ILayerZeroEndpoint {
    function send(
        uint16 _dstChainId,
        bytes calldata _destination,
        bytes calldata _payload,
        address payable _refundAddress,
        address _zroPaymentAddress,
        bytes calldata _adapterParams
    ) external payable;

    function estimateFees(
        uint16 _dstChainId,
        address _userApplication,
        bytes calldata _payload,
        bool _payInZRO,
        bytes calldata _adapterParam
    ) external view returns (uint256 nativeFee, uint256 zroFee);
}

/**
 * @title UnityTrust
 * @notice Main contract for Unity TRUST document registry
 */
contract UnityTrust is
    ERC721,
    ERC721Burnable,
    ERC721URIStorage,
    ERC721Enumerable,
    AccessControl,
    ReentrancyGuard,
    Pausable
{
    // ============ Constants ============

    bytes32 public constant TRUSTEE_ROLE = keccak256("TRUSTEE_ROLE");
    bytes32 public constant BENEFICIARY_ROLE = keccak256("BENEFICIARY_ROLE");
    bytes32 public constant FILING_AGENT_ROLE = keccak256("FILING_AGENT_ROLE");

    // ============ Enums ============

    /**
     * @notice Document categories matching trust structure
     */
    enum DocumentCategory {
        TRUST_STRUCTURE,           // Private Trust Indenture, UCC-1, Certificate of Trust, POA
        IRS_TAX_INTERACTION,       // 8822-B, Explanatory Statement, Tax status codes
        PASSPORT_NATIONALITY,      // DS-11, Explanatory Statement, Non-citizen national process
        VEHICLE_TITLE_ELIMINATION, // MCO, Title elimination template, Plate template
        COURT_PROCEDURE,           // Special appearance, jurisdiction challenges, FRCP 12, FRCrP 12
        CRIMINAL_EXPUNGEMENT,      // State-specific petitions, Mississippi MCA 99-19-71
        CIVIL_FORFEITURE_RECOVERY, // 18 USC 983 claims, innocent owner defense
        LAWSUITS                   // 42 USC 1983, 18 USC 241/242, FRCP complaint format
    }

    enum DocumentStatus {
        PENDING,
        FILED,
        VERIFIED,
        SUPERSEDED
    }

    // ============ Structs ============

    /**
     * @notice Document record structure
     * @param ipfsHash The IPFS CID of the document
     * @param category The document category
     * @param status Current status of the document
     * @param filedBy Address that filed the document
     * @param filedAt Timestamp when document was filed
     * @param documentType Specific document type within category
     * @param zkProofHash Optional hash of zkSNARK proof
     * @param supersededBy Token ID that supersedes this document (0 if current)
     */
    struct Document {
        string ipfsHash;
        DocumentCategory category;
        DocumentStatus status;
        address filedBy;
        uint256 filedAt;
        string documentType;
        bytes32 zkProofHash;
        uint256 supersededBy;
    }

    /**
     * @notice Cross-chain document reference
     */
    struct CrossChainRef {
        uint16 chainId;
        uint256 tokenId;
        bytes32 documentHash;
    }

    // ============ State Variables ============

    /// @notice Counter for token IDs
    uint256 private _tokenIdCounter;

    /// @notice Trust name
    string public trustName;

    /// @notice Trust creation timestamp
    uint256 public immutable trustCreatedAt;

    /// @notice Mapping from token ID to Document
    mapping(uint256 => Document) public documents;

    /// @notice Mapping from category to array of token IDs
    mapping(DocumentCategory => uint256[]) public categoryDocuments;

    /// @notice Mapping from IPFS hash to token ID (prevents duplicates)
    mapping(string => uint256) public ipfsHashToTokenId;

    /// @notice Cross-chain references
    mapping(uint256 => CrossChainRef[]) public crossChainRefs;

    /// @notice zkSNARK verifier contract
    IZkVerifier public zkVerifier;

    /// @notice LayerZero endpoint
    ILayerZeroEndpoint public lzEndpoint;

    /// @notice Trusted remote addresses for LayerZero
    mapping(uint16 => bytes) public trustedRemotes;

    // ============ Events ============

    event DocumentFiled(
        uint256 indexed tokenId,
        DocumentCategory indexed category,
        string ipfsHash,
        string documentType,
        address indexed filedBy,
        uint256 timestamp
    );

    event DocumentVerified(
        uint256 indexed tokenId,
        bytes32 zkProofHash,
        address verifiedBy
    );

    event DocumentSuperseded(
        uint256 indexed oldTokenId,
        uint256 indexed newTokenId
    );

    event CrossChainSync(
        uint256 indexed tokenId,
        uint16 indexed dstChainId,
        bytes32 documentHash
    );

    event ZkVerifierUpdated(address indexed oldVerifier, address indexed newVerifier);

    event TrustedRemoteSet(uint16 indexed chainId, bytes trustedRemote);

    // ============ Errors ============

    error DocumentAlreadyExists(string ipfsHash);
    error InvalidIPFSHash();
    error InvalidCategory();
    error DocumentNotFound(uint256 tokenId);
    error NotDocumentOwner();
    error InvalidZkProof();
    error CrossChainFailed();
    error UntrustedRemote();

    // ============ Constructor ============

    /**
     * @notice Initialize the Unity TRUST contract
     * @param _trustName Name of the trust
     * @param _admin Address of the initial admin (grantor/settlor)
     * @param _lzEndpoint LayerZero endpoint address (address(0) if not using)
     */
    constructor(
        string memory _trustName,
        address _admin,
        address _lzEndpoint
    ) ERC721("Unity TRUST Document", "UTRUST") {
        require(bytes(_trustName).length > 0, "Trust name required");
        require(_admin != address(0), "Invalid admin address");

        trustName = _trustName;
        trustCreatedAt = block.timestamp;

        // Grant roles to admin
        _grantRole(DEFAULT_ADMIN_ROLE, _admin);
        _grantRole(TRUSTEE_ROLE, _admin);
        _grantRole(FILING_AGENT_ROLE, _admin);

        // Set LayerZero endpoint if provided
        if (_lzEndpoint != address(0)) {
            lzEndpoint = ILayerZeroEndpoint(_lzEndpoint);
        }
    }

    // ============ Document Filing Functions ============

    /**
     * @notice File a new document to the trust registry
     * @param _ipfsHash IPFS CID of the document
     * @param _category Document category
     * @param _documentType Specific document type description
     * @param _to Address to mint the document NFT to
     * @return tokenId The ID of the minted document token
     */
    function fileDocument(
        string calldata _ipfsHash,
        DocumentCategory _category,
        string calldata _documentType,
        address _to
    ) external nonReentrant whenNotPaused onlyRole(FILING_AGENT_ROLE) returns (uint256 tokenId) {
        // Validate inputs
        if (bytes(_ipfsHash).length < 46) revert InvalidIPFSHash(); // Minimum CIDv0 length
        if (ipfsHashToTokenId[_ipfsHash] != 0) revert DocumentAlreadyExists(_ipfsHash);

        // Increment and get token ID
        _tokenIdCounter++;
        tokenId = _tokenIdCounter;

        // Create document record
        documents[tokenId] = Document({
            ipfsHash: _ipfsHash,
            category: _category,
            status: DocumentStatus.FILED,
            filedBy: msg.sender,
            filedAt: block.timestamp,
            documentType: _documentType,
            zkProofHash: bytes32(0),
            supersededBy: 0
        });

        // Update mappings
        ipfsHashToTokenId[_ipfsHash] = tokenId;
        categoryDocuments[_category].push(tokenId);

        // Mint NFT
        _safeMint(_to, tokenId);
        _setTokenURI(tokenId, string(abi.encodePacked("ipfs://", _ipfsHash)));

        emit DocumentFiled(
            tokenId,
            _category,
            _ipfsHash,
            _documentType,
            msg.sender,
            block.timestamp
        );
    }

    /**
     * @notice File a document that supersedes an existing one
     * @param _ipfsHash IPFS CID of the new document
     * @param _category Document category
     * @param _documentType Specific document type description
     * @param _to Address to mint the document NFT to
     * @param _supersedesTokenId Token ID of the document being superseded
     * @return tokenId The ID of the minted document token
     */
    function fileSupersedingDocument(
        string calldata _ipfsHash,
        DocumentCategory _category,
        string calldata _documentType,
        address _to,
        uint256 _supersedesTokenId
    ) external nonReentrant whenNotPaused onlyRole(FILING_AGENT_ROLE) returns (uint256 tokenId) {
        // Verify the old document exists
        if (documents[_supersedesTokenId].filedAt == 0) revert DocumentNotFound(_supersedesTokenId);

        // File new document
        if (bytes(_ipfsHash).length < 46) revert InvalidIPFSHash();
        if (ipfsHashToTokenId[_ipfsHash] != 0) revert DocumentAlreadyExists(_ipfsHash);

        _tokenIdCounter++;
        tokenId = _tokenIdCounter;

        documents[tokenId] = Document({
            ipfsHash: _ipfsHash,
            category: _category,
            status: DocumentStatus.FILED,
            filedBy: msg.sender,
            filedAt: block.timestamp,
            documentType: _documentType,
            zkProofHash: bytes32(0),
            supersededBy: 0
        });

        // Mark old document as superseded
        documents[_supersedesTokenId].status = DocumentStatus.SUPERSEDED;
        documents[_supersedesTokenId].supersededBy = tokenId;

        // Update mappings
        ipfsHashToTokenId[_ipfsHash] = tokenId;
        categoryDocuments[_category].push(tokenId);

        // Mint NFT
        _safeMint(_to, tokenId);
        _setTokenURI(tokenId, string(abi.encodePacked("ipfs://", _ipfsHash)));

        emit DocumentSuperseded(_supersedesTokenId, tokenId);
        emit DocumentFiled(tokenId, _category, _ipfsHash, _documentType, msg.sender, block.timestamp);
    }

    // ============ zkSNARK Functions ============

    /**
     * @notice Set the zkSNARK verifier contract
     * @param _verifier Address of the verifier contract
     */
    function setZkVerifier(address _verifier) external onlyRole(DEFAULT_ADMIN_ROLE) {
        address oldVerifier = address(zkVerifier);
        zkVerifier = IZkVerifier(_verifier);
        emit ZkVerifierUpdated(oldVerifier, _verifier);
    }

    /**
     * @notice Verify a document with a zkSNARK proof
     * @dev The proof proves properties about the document without revealing contents
     * @param _tokenId Token ID of the document
     * @param _pA First element of the proof
     * @param _pB Second element of the proof
     * @param _pC Third element of the proof
     * @param _pubSignals Public signals from the proof
     */
    function verifyDocumentWithProof(
        uint256 _tokenId,
        uint256[2] calldata _pA,
        uint256[2][2] calldata _pB,
        uint256[2] calldata _pC,
        uint256[] calldata _pubSignals
    ) external nonReentrant onlyRole(TRUSTEE_ROLE) {
        if (documents[_tokenId].filedAt == 0) revert DocumentNotFound(_tokenId);
        if (address(zkVerifier) == address(0)) revert InvalidZkProof();

        // Verify the proof
        bool isValid = zkVerifier.verifyProof(_pA, _pB, _pC, _pubSignals);
        if (!isValid) revert InvalidZkProof();

        // Store proof hash and update status
        bytes32 proofHash = keccak256(abi.encode(_pA, _pB, _pC, _pubSignals));
        documents[_tokenId].zkProofHash = proofHash;
        documents[_tokenId].status = DocumentStatus.VERIFIED;

        emit DocumentVerified(_tokenId, proofHash, msg.sender);
    }

    // ============ LayerZero Cross-Chain Functions ============

    /**
     * @notice Set trusted remote contract for a chain
     * @param _chainId LayerZero chain ID
     * @param _trustedRemote Trusted remote address (packed with local address)
     */
    function setTrustedRemote(
        uint16 _chainId,
        bytes calldata _trustedRemote
    ) external onlyRole(DEFAULT_ADMIN_ROLE) {
        trustedRemotes[_chainId] = _trustedRemote;
        emit TrustedRemoteSet(_chainId, _trustedRemote);
    }

    /**
     * @notice Sync a document to another chain via LayerZero
     * @param _tokenId Token ID to sync
     * @param _dstChainId Destination chain ID
     * @param _adapterParams LayerZero adapter parameters
     */
    function syncDocumentCrossChain(
        uint256 _tokenId,
        uint16 _dstChainId,
        bytes calldata _adapterParams
    ) external payable nonReentrant whenNotPaused {
        if (ownerOf(_tokenId) != msg.sender) revert NotDocumentOwner();
        if (documents[_tokenId].filedAt == 0) revert DocumentNotFound(_tokenId);
        if (address(lzEndpoint) == address(0)) revert CrossChainFailed();
        if (trustedRemotes[_dstChainId].length == 0) revert UntrustedRemote();

        Document memory doc = documents[_tokenId];
        bytes32 documentHash = keccak256(abi.encode(doc.ipfsHash, doc.category, doc.documentType));

        // Encode payload
        bytes memory payload = abi.encode(
            _tokenId,
            doc.ipfsHash,
            uint8(doc.category),
            doc.documentType,
            msg.sender
        );

        // Send via LayerZero
        lzEndpoint.send{value: msg.value}(
            _dstChainId,
            trustedRemotes[_dstChainId],
            payload,
            payable(msg.sender),
            address(0),
            _adapterParams
        );

        // Store cross-chain reference
        crossChainRefs[_tokenId].push(CrossChainRef({
            chainId: _dstChainId,
            tokenId: _tokenId, // Will be updated when confirmation received
            documentHash: documentHash
        }));

        emit CrossChainSync(_tokenId, _dstChainId, documentHash);
    }

    /**
     * @notice Estimate fees for cross-chain sync
     * @param _tokenId Token ID to sync
     * @param _dstChainId Destination chain ID
     * @param _adapterParams LayerZero adapter parameters
     */
    function estimateSyncFee(
        uint256 _tokenId,
        uint16 _dstChainId,
        bytes calldata _adapterParams
    ) external view returns (uint256 nativeFee, uint256 zroFee) {
        Document memory doc = documents[_tokenId];

        bytes memory payload = abi.encode(
            _tokenId,
            doc.ipfsHash,
            uint8(doc.category),
            doc.documentType,
            msg.sender
        );

        return lzEndpoint.estimateFees(
            _dstChainId,
            address(this),
            payload,
            false,
            _adapterParams
        );
    }

    /**
     * @notice Receive cross-chain message (called by LayerZero endpoint)
     * @param _srcChainId Source chain ID
     * @param _srcAddress Source address
     * @param _payload Message payload
     */
    function lzReceive(
        uint16 _srcChainId,
        bytes calldata _srcAddress,
        uint64, // nonce
        bytes calldata _payload
    ) external {
        require(msg.sender == address(lzEndpoint), "Invalid endpoint");
        require(
            keccak256(_srcAddress) == keccak256(trustedRemotes[_srcChainId]),
            "Untrusted source"
        );

        // Decode and process payload
        (
            uint256 srcTokenId,
            string memory ipfsHash,
            uint8 category,
            string memory documentType,
            address originalOwner
        ) = abi.decode(_payload, (uint256, string, uint8, string, address));

        // Mint mirrored document on this chain
        _tokenIdCounter++;
        uint256 tokenId = _tokenIdCounter;

        documents[tokenId] = Document({
            ipfsHash: ipfsHash,
            category: DocumentCategory(category),
            status: DocumentStatus.FILED,
            filedBy: address(this), // Filed by contract (cross-chain)
            filedAt: block.timestamp,
            documentType: documentType,
            zkProofHash: bytes32(0),
            supersededBy: 0
        });

        ipfsHashToTokenId[ipfsHash] = tokenId;
        categoryDocuments[DocumentCategory(category)].push(tokenId);

        _safeMint(originalOwner, tokenId);
        _setTokenURI(tokenId, string(abi.encodePacked("ipfs://", ipfsHash)));

        // Store cross-chain reference
        bytes32 docHash = keccak256(abi.encode(ipfsHash, category, documentType));
        crossChainRefs[tokenId].push(CrossChainRef({
            chainId: _srcChainId,
            tokenId: srcTokenId,
            documentHash: docHash
        }));
    }

    // ============ View Functions ============

    /**
     * @notice Get all documents in a category
     * @param _category The document category
     * @return tokenIds Array of token IDs in the category
     */
    function getDocumentsByCategory(
        DocumentCategory _category
    ) external view returns (uint256[] memory) {
        return categoryDocuments[_category];
    }

    /**
     * @notice Get document details
     * @param _tokenId Token ID of the document
     */
    function getDocument(uint256 _tokenId) external view returns (Document memory) {
        if (documents[_tokenId].filedAt == 0) revert DocumentNotFound(_tokenId);
        return documents[_tokenId];
    }

    /**
     * @notice Get all documents filed by an address
     * @param _filer Address of the filer
     * @return tokenIds Array of token IDs filed by the address
     */
    function getDocumentsByFiler(address _filer) external view returns (uint256[] memory) {
        uint256 total = _tokenIdCounter;
        uint256 count = 0;

        // First pass: count documents
        for (uint256 i = 1; i <= total; i++) {
            if (documents[i].filedBy == _filer) {
                count++;
            }
        }

        // Second pass: collect token IDs
        uint256[] memory result = new uint256[](count);
        uint256 index = 0;
        for (uint256 i = 1; i <= total; i++) {
            if (documents[i].filedBy == _filer) {
                result[index] = i;
                index++;
            }
        }

        return result;
    }

    /**
     * @notice Get cross-chain references for a document
     * @param _tokenId Token ID
     */
    function getCrossChainRefs(uint256 _tokenId) external view returns (CrossChainRef[] memory) {
        return crossChainRefs[_tokenId];
    }

    /**
     * @notice Get total number of documents filed
     */
    function totalDocuments() external view returns (uint256) {
        return _tokenIdCounter;
    }

    /**
     * @notice Get category name as string
     * @param _category The category enum value
     */
    function getCategoryName(DocumentCategory _category) external pure returns (string memory) {
        if (_category == DocumentCategory.TRUST_STRUCTURE) return "Trust Structure";
        if (_category == DocumentCategory.IRS_TAX_INTERACTION) return "IRS/Tax Interaction";
        if (_category == DocumentCategory.PASSPORT_NATIONALITY) return "Passport/Nationality";
        if (_category == DocumentCategory.VEHICLE_TITLE_ELIMINATION) return "Vehicle Title Elimination";
        if (_category == DocumentCategory.COURT_PROCEDURE) return "Court Procedure";
        if (_category == DocumentCategory.CRIMINAL_EXPUNGEMENT) return "Criminal Expungement";
        if (_category == DocumentCategory.CIVIL_FORFEITURE_RECOVERY) return "Civil Forfeiture Recovery";
        if (_category == DocumentCategory.LAWSUITS) return "Lawsuits";
        return "Unknown";
    }

    // ============ Admin Functions ============

    /**
     * @notice Pause the contract
     */
    function pause() external onlyRole(DEFAULT_ADMIN_ROLE) {
        _pause();
    }

    /**
     * @notice Unpause the contract
     */
    function unpause() external onlyRole(DEFAULT_ADMIN_ROLE) {
        _unpause();
    }

    /**
     * @notice Update LayerZero endpoint
     * @param _newEndpoint New endpoint address
     */
    function setLzEndpoint(address _newEndpoint) external onlyRole(DEFAULT_ADMIN_ROLE) {
        lzEndpoint = ILayerZeroEndpoint(_newEndpoint);
    }

    // ============ Required Overrides ============

    function _update(
        address to,
        uint256 tokenId,
        address auth
    ) internal override(ERC721, ERC721Enumerable) returns (address) {
        return super._update(to, tokenId, auth);
    }

    function _increaseBalance(
        address account,
        uint128 value
    ) internal override(ERC721, ERC721Enumerable) {
        super._increaseBalance(account, value);
    }

    function tokenURI(
        uint256 tokenId
    ) public view override(ERC721, ERC721URIStorage) returns (string memory) {
        return super.tokenURI(tokenId);
    }

    function supportsInterface(
        bytes4 interfaceId
    ) public view override(ERC721, ERC721Enumerable, ERC721URIStorage, AccessControl) returns (bool) {
        return super.supportsInterface(interfaceId);
    }
}
