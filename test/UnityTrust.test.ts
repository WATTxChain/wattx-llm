import { expect } from "chai";
import { ethers } from "hardhat";
import { UnityTrust, ZkDocumentVerifier } from "../typechain-types";
import { SignerWithAddress } from "@nomicfoundation/hardhat-ethers/signers";

describe("UnityTrust", function () {
  let unityTrust: UnityTrust;
  let zkVerifier: ZkDocumentVerifier;
  let owner: SignerWithAddress;
  let trustee: SignerWithAddress;
  let filingAgent: SignerWithAddress;
  let beneficiary: SignerWithAddress;
  let other: SignerWithAddress;

  // Document categories enum values
  const Categories = {
    TRUST_STRUCTURE: 0,
    IRS_TAX_INTERACTION: 1,
    PASSPORT_NATIONALITY: 2,
    VEHICLE_TITLE_ELIMINATION: 3,
    COURT_PROCEDURE: 4,
    CRIMINAL_EXPUNGEMENT: 5,
    CIVIL_FORFEITURE_RECOVERY: 6,
    LAWSUITS: 7,
  };

  // Sample IPFS hashes (CIDv0 format)
  const sampleIPFS = {
    trustIndenture: "QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbdG",
    ucc1: "QmZTR5bcpQD7cFgTorqxZDYaew1Wqgfbd2ud9QqGPAkK2V",
    certificateOfTrust: "QmTp4WL26Xf2FMRRJmTKfKKwAJP6VGfZMLe3hXSjKZ9Cky",
    powerOfAttorney: "QmPK1s3pNYLi9ERiq3BDxKa4XosgWwFRQUydHUtz4YgpqB",
  };

  beforeEach(async function () {
    [owner, trustee, filingAgent, beneficiary, other] = await ethers.getSigners();

    // Deploy ZkDocumentVerifier
    const ZkVerifier = await ethers.getContractFactory("ZkDocumentVerifier");
    zkVerifier = await ZkVerifier.deploy();
    await zkVerifier.waitForDeployment();

    // Deploy UnityTrust
    const UnityTrust = await ethers.getContractFactory("UnityTrust");
    unityTrust = await UnityTrust.deploy(
      "Unity TRUST",
      owner.address,
      ethers.ZeroAddress // No LayerZero for tests
    );
    await unityTrust.waitForDeployment();

    // Set up zkVerifier
    await unityTrust.setZkVerifier(await zkVerifier.getAddress());

    // Grant roles
    const TRUSTEE_ROLE = await unityTrust.TRUSTEE_ROLE();
    const FILING_AGENT_ROLE = await unityTrust.FILING_AGENT_ROLE();
    const BENEFICIARY_ROLE = await unityTrust.BENEFICIARY_ROLE();

    await unityTrust.grantRole(TRUSTEE_ROLE, trustee.address);
    await unityTrust.grantRole(FILING_AGENT_ROLE, filingAgent.address);
    await unityTrust.grantRole(BENEFICIARY_ROLE, beneficiary.address);
  });

  describe("Deployment", function () {
    it("Should set the correct trust name", async function () {
      expect(await unityTrust.trustName()).to.equal("Unity TRUST");
    });

    it("Should set the trust creation timestamp", async function () {
      const timestamp = await unityTrust.trustCreatedAt();
      expect(timestamp).to.be.gt(0);
    });

    it("Should grant admin role to deployer", async function () {
      const DEFAULT_ADMIN_ROLE = await unityTrust.DEFAULT_ADMIN_ROLE();
      expect(await unityTrust.hasRole(DEFAULT_ADMIN_ROLE, owner.address)).to.be.true;
    });

    it("Should set correct ERC721 metadata", async function () {
      expect(await unityTrust.name()).to.equal("Unity TRUST Document");
      expect(await unityTrust.symbol()).to.equal("UTRUST");
    });
  });

  describe("Document Filing", function () {
    it("Should allow filing agent to file a document", async function () {
      const tx = await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.trustIndenture,
        Categories.TRUST_STRUCTURE,
        "Private Trust Indenture",
        beneficiary.address
      );

      await expect(tx)
        .to.emit(unityTrust, "DocumentFiled")
        .withArgs(
          1,
          Categories.TRUST_STRUCTURE,
          sampleIPFS.trustIndenture,
          "Private Trust Indenture",
          filingAgent.address,
          await getBlockTimestamp(tx)
        );

      // Check NFT ownership
      expect(await unityTrust.ownerOf(1)).to.equal(beneficiary.address);

      // Check document details
      const doc = await unityTrust.getDocument(1);
      expect(doc.ipfsHash).to.equal(sampleIPFS.trustIndenture);
      expect(doc.category).to.equal(Categories.TRUST_STRUCTURE);
      expect(doc.documentType).to.equal("Private Trust Indenture");
      expect(doc.filedBy).to.equal(filingAgent.address);
    });

    it("Should not allow non-filing agent to file documents", async function () {
      await expect(
        unityTrust.connect(other).fileDocument(
          sampleIPFS.trustIndenture,
          Categories.TRUST_STRUCTURE,
          "Private Trust Indenture",
          other.address
        )
      ).to.be.reverted;
    });

    it("Should prevent duplicate IPFS hashes", async function () {
      await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.trustIndenture,
        Categories.TRUST_STRUCTURE,
        "Private Trust Indenture",
        beneficiary.address
      );

      await expect(
        unityTrust.connect(filingAgent).fileDocument(
          sampleIPFS.trustIndenture,
          Categories.TRUST_STRUCTURE,
          "Duplicate",
          beneficiary.address
        )
      ).to.be.revertedWithCustomError(unityTrust, "DocumentAlreadyExists");
    });

    it("Should reject invalid IPFS hashes", async function () {
      await expect(
        unityTrust.connect(filingAgent).fileDocument(
          "short",
          Categories.TRUST_STRUCTURE,
          "Invalid Hash",
          beneficiary.address
        )
      ).to.be.revertedWithCustomError(unityTrust, "InvalidIPFSHash");
    });
  });

  describe("Document Categories", function () {
    it("Should correctly categorize documents", async function () {
      // File documents in different categories
      await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.trustIndenture,
        Categories.TRUST_STRUCTURE,
        "Private Trust Indenture",
        beneficiary.address
      );

      await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.ucc1,
        Categories.TRUST_STRUCTURE,
        "UCC-1 Financing Statement",
        beneficiary.address
      );

      await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.certificateOfTrust,
        Categories.IRS_TAX_INTERACTION,
        "8822-B Form",
        beneficiary.address
      );

      // Check category documents
      const trustDocs = await unityTrust.getDocumentsByCategory(Categories.TRUST_STRUCTURE);
      expect(trustDocs.length).to.equal(2);
      expect(trustDocs[0]).to.equal(1);
      expect(trustDocs[1]).to.equal(2);

      const irsDocs = await unityTrust.getDocumentsByCategory(Categories.IRS_TAX_INTERACTION);
      expect(irsDocs.length).to.equal(1);
      expect(irsDocs[0]).to.equal(3);
    });

    it("Should return correct category names", async function () {
      expect(await unityTrust.getCategoryName(Categories.TRUST_STRUCTURE)).to.equal("Trust Structure");
      expect(await unityTrust.getCategoryName(Categories.IRS_TAX_INTERACTION)).to.equal("IRS/Tax Interaction");
      expect(await unityTrust.getCategoryName(Categories.PASSPORT_NATIONALITY)).to.equal("Passport/Nationality");
      expect(await unityTrust.getCategoryName(Categories.VEHICLE_TITLE_ELIMINATION)).to.equal("Vehicle Title Elimination");
      expect(await unityTrust.getCategoryName(Categories.COURT_PROCEDURE)).to.equal("Court Procedure");
      expect(await unityTrust.getCategoryName(Categories.CRIMINAL_EXPUNGEMENT)).to.equal("Criminal Expungement");
      expect(await unityTrust.getCategoryName(Categories.CIVIL_FORFEITURE_RECOVERY)).to.equal("Civil Forfeiture Recovery");
      expect(await unityTrust.getCategoryName(Categories.LAWSUITS)).to.equal("Lawsuits");
    });
  });

  describe("Document Superseding", function () {
    it("Should allow superseding a document", async function () {
      // File original document
      await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.trustIndenture,
        Categories.TRUST_STRUCTURE,
        "Private Trust Indenture v1",
        beneficiary.address
      );

      // Supersede with new version
      const tx = await unityTrust.connect(filingAgent).fileSupersedingDocument(
        sampleIPFS.ucc1,
        Categories.TRUST_STRUCTURE,
        "Private Trust Indenture v2",
        beneficiary.address,
        1
      );

      await expect(tx).to.emit(unityTrust, "DocumentSuperseded").withArgs(1, 2);

      // Check old document status
      const oldDoc = await unityTrust.getDocument(1);
      expect(oldDoc.status).to.equal(3); // SUPERSEDED
      expect(oldDoc.supersededBy).to.equal(2);

      // Check new document
      const newDoc = await unityTrust.getDocument(2);
      expect(newDoc.status).to.equal(1); // FILED
    });
  });

  describe("NFT Functionality", function () {
    beforeEach(async function () {
      await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.trustIndenture,
        Categories.TRUST_STRUCTURE,
        "Private Trust Indenture",
        beneficiary.address
      );
    });

    it("Should allow token transfer", async function () {
      await unityTrust.connect(beneficiary).transferFrom(beneficiary.address, other.address, 1);
      expect(await unityTrust.ownerOf(1)).to.equal(other.address);
    });

    it("Should allow token burning", async function () {
      await unityTrust.connect(beneficiary).burn(1);
      await expect(unityTrust.ownerOf(1)).to.be.reverted;
    });

    it("Should return correct token URI", async function () {
      const uri = await unityTrust.tokenURI(1);
      expect(uri).to.equal(`ipfs://${sampleIPFS.trustIndenture}`);
    });

    it("Should track total supply correctly", async function () {
      expect(await unityTrust.totalSupply()).to.equal(1);

      await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.ucc1,
        Categories.TRUST_STRUCTURE,
        "UCC-1",
        beneficiary.address
      );

      expect(await unityTrust.totalSupply()).to.equal(2);
    });
  });

  describe("Access Control", function () {
    it("Should allow admin to pause contract", async function () {
      await unityTrust.connect(owner).pause();
      expect(await unityTrust.paused()).to.be.true;

      await expect(
        unityTrust.connect(filingAgent).fileDocument(
          sampleIPFS.trustIndenture,
          Categories.TRUST_STRUCTURE,
          "Test",
          beneficiary.address
        )
      ).to.be.reverted;
    });

    it("Should allow admin to unpause contract", async function () {
      await unityTrust.connect(owner).pause();
      await unityTrust.connect(owner).unpause();
      expect(await unityTrust.paused()).to.be.false;
    });

    it("Should allow admin to grant roles", async function () {
      const FILING_AGENT_ROLE = await unityTrust.FILING_AGENT_ROLE();
      await unityTrust.connect(owner).grantRole(FILING_AGENT_ROLE, other.address);
      expect(await unityTrust.hasRole(FILING_AGENT_ROLE, other.address)).to.be.true;
    });

    it("Should allow admin to revoke roles", async function () {
      const FILING_AGENT_ROLE = await unityTrust.FILING_AGENT_ROLE();
      await unityTrust.connect(owner).revokeRole(FILING_AGENT_ROLE, filingAgent.address);
      expect(await unityTrust.hasRole(FILING_AGENT_ROLE, filingAgent.address)).to.be.false;
    });
  });

  describe("View Functions", function () {
    beforeEach(async function () {
      await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.trustIndenture,
        Categories.TRUST_STRUCTURE,
        "Doc 1",
        beneficiary.address
      );
      await unityTrust.connect(filingAgent).fileDocument(
        sampleIPFS.ucc1,
        Categories.TRUST_STRUCTURE,
        "Doc 2",
        beneficiary.address
      );
    });

    it("Should return total documents", async function () {
      expect(await unityTrust.totalDocuments()).to.equal(2);
    });

    it("Should return documents by filer", async function () {
      const docs = await unityTrust.getDocumentsByFiler(filingAgent.address);
      expect(docs.length).to.equal(2);
    });

    it("Should return correct IPFS hash to token ID mapping", async function () {
      expect(await unityTrust.ipfsHashToTokenId(sampleIPFS.trustIndenture)).to.equal(1);
      expect(await unityTrust.ipfsHashToTokenId(sampleIPFS.ucc1)).to.equal(2);
    });
  });

  // Helper function to get block timestamp
  async function getBlockTimestamp(tx: any): Promise<number> {
    const receipt = await tx.wait();
    const block = await ethers.provider.getBlock(receipt.blockNumber);
    return block!.timestamp;
  }
});
