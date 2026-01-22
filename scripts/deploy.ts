import { ethers, network } from "hardhat";

/**
 * Unity TRUST Deployment Script
 *
 * Deploy with:
 *   npx hardhat run scripts/deploy.ts --network <network>
 *
 * Networks configured:
 *   - localhost (Hardhat local node)
 *   - ethereum (Mainnet)
 *   - polygon (Polygon PoS)
 *   - arbitrum (Arbitrum One)
 *   - optimism (OP Mainnet)
 *   - base (Base)
 *   - avalanche (Avalanche C-Chain)
 */

// LayerZero Endpoint addresses by chain
const LZ_ENDPOINTS: Record<string, string> = {
  ethereum: "0x66A71Dcef29A0fFBDBE3c6a460a3B5BC225Cd675",
  polygon: "0x3c2269811836af69497E5F486A85D7316753cf62",
  arbitrum: "0x3c2269811836af69497E5F486A85D7316753cf62",
  optimism: "0x3c2269811836af69497E5F486A85D7316753cf62",
  avalanche: "0x3c2269811836af69497E5F486A85D7316753cf62",
  base: "0xb6319cC6c8c27A8F5dAF0dD3DF91EA35C4720dd7",
  localhost: ethers.ZeroAddress, // No LayerZero on local
};

// LayerZero Chain IDs
const LZ_CHAIN_IDS: Record<string, number> = {
  ethereum: 101,
  polygon: 109,
  arbitrum: 110,
  optimism: 111,
  avalanche: 106,
  base: 184,
};

interface DeploymentResult {
  unityTrust: string;
  zkVerifier: string;
  network: string;
  deployer: string;
  timestamp: number;
}

async function main(): Promise<DeploymentResult> {
  const [deployer] = await ethers.getSigners();
  const networkName = network.name;

  console.log("=".repeat(60));
  console.log("Unity TRUST Deployment");
  console.log("=".repeat(60));
  console.log(`Network: ${networkName}`);
  console.log(`Deployer: ${deployer.address}`);
  console.log(`Balance: ${ethers.formatEther(await ethers.provider.getBalance(deployer.address))} ETH`);
  console.log("=".repeat(60));

  // Get LayerZero endpoint for this network
  const lzEndpoint = LZ_ENDPOINTS[networkName] || ethers.ZeroAddress;
  console.log(`LayerZero Endpoint: ${lzEndpoint === ethers.ZeroAddress ? "Not configured" : lzEndpoint}`);

  // Deploy zkSNARK Verifier first
  console.log("\n1. Deploying ZkDocumentVerifier...");
  const ZkVerifier = await ethers.getContractFactory("ZkDocumentVerifier");
  const zkVerifier = await ZkVerifier.deploy();
  await zkVerifier.waitForDeployment();
  const zkVerifierAddress = await zkVerifier.getAddress();
  console.log(`   ZkDocumentVerifier deployed to: ${zkVerifierAddress}`);

  // Deploy Unity TRUST
  console.log("\n2. Deploying UnityTrust...");
  const UnityTrust = await ethers.getContractFactory("UnityTrust");
  const unityTrust = await UnityTrust.deploy(
    "Unity TRUST",      // Trust name
    deployer.address,   // Admin address
    lzEndpoint          // LayerZero endpoint
  );
  await unityTrust.waitForDeployment();
  const unityTrustAddress = await unityTrust.getAddress();
  console.log(`   UnityTrust deployed to: ${unityTrustAddress}`);

  // Configure zkSNARK verifier
  console.log("\n3. Configuring zkSNARK verifier...");
  const setVerifierTx = await unityTrust.setZkVerifier(zkVerifierAddress);
  await setVerifierTx.wait();
  console.log(`   Verifier configured: ${zkVerifierAddress}`);

  // Summary
  console.log("\n" + "=".repeat(60));
  console.log("Deployment Complete!");
  console.log("=".repeat(60));
  console.log(`\nContract Addresses:`);
  console.log(`  UnityTrust:        ${unityTrustAddress}`);
  console.log(`  ZkDocumentVerifier: ${zkVerifierAddress}`);

  console.log(`\nRoles Granted to ${deployer.address}:`);
  console.log(`  - DEFAULT_ADMIN_ROLE`);
  console.log(`  - TRUSTEE_ROLE`);
  console.log(`  - FILING_AGENT_ROLE`);

  if (lzEndpoint !== ethers.ZeroAddress) {
    console.log(`\nLayerZero Configuration:`);
    console.log(`  Endpoint: ${lzEndpoint}`);
    console.log(`  Chain ID: ${LZ_CHAIN_IDS[networkName]}`);
    console.log(`\n  To enable cross-chain, call setTrustedRemote() for each chain.`);
  }

  console.log("\n" + "=".repeat(60));
  console.log("Next Steps:");
  console.log("=".repeat(60));
  console.log(`
1. Verify contracts on block explorer:
   npx hardhat verify --network ${networkName} ${unityTrustAddress} "Unity TRUST" "${deployer.address}" "${lzEndpoint}"
   npx hardhat verify --network ${networkName} ${zkVerifierAddress}

2. Grant roles to additional trustees/agents:
   await unityTrust.grantRole(TRUSTEE_ROLE, "<address>")
   await unityTrust.grantRole(FILING_AGENT_ROLE, "<address>")

3. File your first document:
   await unityTrust.fileDocument(
     "QmYourIPFSHash...",           // IPFS CID
     0,                              // Category: TRUST_STRUCTURE
     "Private Trust Indenture",     // Document type
     "${deployer.address}"          // Recipient
   )

4. For cross-chain deployment:
   - Deploy to additional networks
   - Call setTrustedRemote() on each deployment
   - Configure LayerZero adapter params
`);

  return {
    unityTrust: unityTrustAddress,
    zkVerifier: zkVerifierAddress,
    network: networkName,
    deployer: deployer.address,
    timestamp: Date.now(),
  };
}

main()
  .then((result) => {
    console.log("\nDeployment JSON:");
    console.log(JSON.stringify(result, null, 2));
    process.exit(0);
  })
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });
