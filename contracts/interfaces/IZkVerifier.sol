// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title IZkVerifier
 * @notice Interface for zkSNARK proof verification
 * @dev Implement this interface with your specific circuit verifier
 */
interface IZkVerifier {
    /**
     * @notice Verify a Groth16 proof
     * @param _pA First proof element (G1 point)
     * @param _pB Second proof element (G2 point)
     * @param _pC Third proof element (G1 point)
     * @param _pubSignals Public signals (inputs) for the proof
     * @return True if proof is valid
     */
    function verifyProof(
        uint256[2] calldata _pA,
        uint256[2][2] calldata _pB,
        uint256[2] calldata _pC,
        uint256[] calldata _pubSignals
    ) external view returns (bool);
}
