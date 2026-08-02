"""
iExec Decentralized Compute Integration
========================================
Integrates iExec for confidential computing using TEEs

Features:
- Execute LLM inference in TEE enclaves
- Protect sensitive data with DataProtector
- Oracle integration for on-chain verification
- Distributed compute across iExec network

Requires: npm install iexec @iexec/dataprotector
"""

import asyncio
import json
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Dict, Any, List
from enum import Enum
import logging

logger = logging.getLogger("GH0ST_B0Y.iExec")


class TaskStatus(Enum):
    PENDING = "pending"
    COMPUTING = "computing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class IExecConfig:
    """Configuration for iExec integration"""
    wallet_path: Optional[Path] = None
    chain: str = "bellecour"  # iExec sidechain
    hub_address: Optional[str] = None
    sms_url: str = "https://sms.scone-prod.v8-bellecour.iex.ec"
    result_proxy_url: str = "https://result.v8-bellecour.iex.ec"
    ipfs_gateway: str = "https://ipfs-gateway.v8-bellecour.iex.ec"

    # TEE configuration
    tee_framework: str = "scone"  # or "gramine"
    workerpool: str = "prod-v8-bellecour.main.pools.iexec.eth"

    # Compute parameters
    max_price: int = 0  # RLC in nRLC
    trust_level: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chain": self.chain,
            "sms": self.sms_url,
            "resultProxy": self.result_proxy_url,
            "ipfsGateway": self.ipfs_gateway,
            "hub": self.hub_address
        }


@dataclass
class ComputeTask:
    """A compute task to execute on iExec"""
    task_id: str
    app_address: str
    dataset_address: Optional[str] = None
    args: str = ""
    input_files: List[str] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[Dict[str, Any]] = None
    deal_id: Optional[str] = None
    error: Optional[str] = None


@dataclass
class ComputeResult:
    """Result from iExec compute task"""
    task_id: str
    success: bool
    output: Optional[str] = None
    output_files: List[str] = field(default_factory=list)
    error: Optional[str] = None
    gas_used: int = 0
    execution_time: float = 0.0


class IExecCompute:
    """
    iExec decentralized compute integration for GH0ST_B0Y

    Enables confidential LLM inference using TEEs on the iExec network.
    Data is protected and computation is verifiable on-chain.
    """

    def __init__(self, config: Optional[IExecConfig] = None):
        self.config = config or IExecConfig()
        self._initialized = False
        self._wallet_address = None

    async def initialize(self) -> bool:
        """Initialize iExec SDK connection"""
        try:
            # Check if iExec CLI is available
            result = await self._run_iexec_cmd(["--version"])
            if result.returncode != 0:
                logger.error("iExec CLI not found. Install with: npm install -g iexec")
                return False

            logger.info(f"iExec SDK initialized: {result.stdout.strip()}")

            # Get wallet address if available
            wallet_result = await self._run_iexec_cmd(["wallet", "show"])
            if wallet_result.returncode == 0:
                # Parse wallet address from output
                for line in wallet_result.stdout.split('\n'):
                    if 'address' in line.lower():
                        self._wallet_address = line.split(':')[-1].strip()
                        break

            self._initialized = True
            return True

        except Exception as e:
            logger.error(f"Failed to initialize iExec: {e}")
            return False

    async def _run_iexec_cmd(
        self,
        args: List[str],
        cwd: Optional[Path] = None
    ) -> subprocess.CompletedProcess:
        """Run iExec CLI command"""
        cmd = ["iexec"] + args

        # Add chain flag if not already present
        if "--chain" not in args and self.config.chain:
            cmd.extend(["--chain", self.config.chain])

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            lambda: subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=cwd
            )
        )

    async def protect_data(
        self,
        data: bytes,
        name: str,
        schema: Optional[Dict[str, str]] = None
    ) -> Optional[str]:
        """
        Protect data using iExec DataProtector

        Args:
            data: Raw data to protect
            name: Name for the protected data
            schema: Optional schema for structured data

        Returns:
            Protected data address or None if failed
        """
        if not self._initialized:
            await self.initialize()

        try:
            # Create temp file with data
            with tempfile.NamedTemporaryFile(mode='wb', delete=False) as f:
                f.write(data)
                temp_path = f.name

            # Use dataprotector CLI
            args = [
                "dataset", "push",
                "--name", name,
                temp_path
            ]

            if schema:
                args.extend(["--schema", json.dumps(schema)])

            result = await self._run_iexec_cmd(args)

            # Clean up
            Path(temp_path).unlink(missing_ok=True)

            if result.returncode != 0:
                logger.error(f"DataProtector failed: {result.stderr}")
                return None

            # Parse dataset address from output
            for line in result.stdout.split('\n'):
                if '0x' in line:
                    return line.strip()

            return None

        except Exception as e:
            logger.error(f"Failed to protect data: {e}")
            return None

    async def create_tee_task(
        self,
        app_address: str,
        args: str = "",
        dataset_address: Optional[str] = None,
        input_files: Optional[List[str]] = None,
        callback_url: Optional[str] = None
    ) -> Optional[ComputeTask]:
        """
        Create a TEE compute task on iExec

        Args:
            app_address: Address of the iExec app to run
            args: Arguments to pass to the app
            dataset_address: Optional protected dataset address
            input_files: Optional list of input file URLs
            callback_url: Optional callback URL for result notification

        Returns:
            ComputeTask object or None if failed
        """
        if not self._initialized:
            await self.initialize()

        try:
            # Build order parameters
            order_params = {
                "app": app_address,
                "workerpool": self.config.workerpool,
                "category": 0,
                "params": {
                    "iexec_args": args,
                }
            }

            if dataset_address:
                order_params["dataset"] = dataset_address

            if input_files:
                order_params["params"]["iexec_input_files"] = input_files

            if callback_url:
                order_params["params"]["iexec_result_callback"] = callback_url

            # Create request order
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
                json.dump(order_params, f)
                order_file = f.name

            # Run order
            result = await self._run_iexec_cmd([
                "order", "fill",
                "--force",
                "--params", order_file
            ])

            Path(order_file).unlink(missing_ok=True)

            if result.returncode != 0:
                logger.error(f"Failed to create task: {result.stderr}")
                return None

            # Parse deal ID from output
            deal_id = None
            for line in result.stdout.split('\n'):
                if 'dealid' in line.lower() or 'deal' in line.lower():
                    parts = line.split(':')
                    if len(parts) > 1:
                        deal_id = parts[-1].strip()
                        break

            task = ComputeTask(
                task_id=deal_id or "pending",
                app_address=app_address,
                dataset_address=dataset_address,
                args=args,
                input_files=input_files or [],
                status=TaskStatus.PENDING,
                deal_id=deal_id
            )

            return task

        except Exception as e:
            logger.error(f"Failed to create TEE task: {e}")
            return None

    async def wait_for_task(
        self,
        task: ComputeTask,
        timeout: int = 300
    ) -> ComputeResult:
        """
        Wait for a compute task to complete

        Args:
            task: The ComputeTask to wait for
            timeout: Maximum wait time in seconds

        Returns:
            ComputeResult with output or error
        """
        if not task.deal_id:
            return ComputeResult(
                task_id=task.task_id,
                success=False,
                error="No deal ID available"
            )

        start_time = asyncio.get_event_loop().time()

        while (asyncio.get_event_loop().time() - start_time) < timeout:
            # Check task status
            result = await self._run_iexec_cmd([
                "deal", "show", task.deal_id
            ])

            if result.returncode == 0:
                output = result.stdout.lower()

                if "completed" in output or "finalized" in output:
                    # Task completed - fetch results
                    return await self._fetch_task_result(task)

                elif "failed" in output or "error" in output:
                    return ComputeResult(
                        task_id=task.task_id,
                        success=False,
                        error="Task failed on iExec network"
                    )

            await asyncio.sleep(10)  # Poll every 10 seconds

        return ComputeResult(
            task_id=task.task_id,
            success=False,
            error=f"Task timed out after {timeout} seconds"
        )

    async def _fetch_task_result(self, task: ComputeTask) -> ComputeResult:
        """Fetch results from completed task"""
        try:
            # Download task results
            result = await self._run_iexec_cmd([
                "task", "show", task.task_id,
                "--download"
            ])

            if result.returncode != 0:
                return ComputeResult(
                    task_id=task.task_id,
                    success=False,
                    error=f"Failed to fetch results: {result.stderr}"
                )

            # Parse output
            return ComputeResult(
                task_id=task.task_id,
                success=True,
                output=result.stdout
            )

        except Exception as e:
            return ComputeResult(
                task_id=task.task_id,
                success=False,
                error=str(e)
            )

    async def create_oracle_update(
        self,
        oracle_id: str,
        api_url: str,
        json_path: str
    ) -> Optional[Dict[str, Any]]:
        """
        Create an oracle update using iExec Oracle Factory

        Args:
            oracle_id: The oracle ID to update
            api_url: API URL to fetch data from
            json_path: JSONPath to extract value

        Returns:
            Oracle update result or None if failed
        """
        try:
            result = await self._run_iexec_cmd([
                "oracle", "update",
                oracle_id,
                "--url", api_url,
                "--path", json_path
            ])

            if result.returncode != 0:
                logger.error(f"Oracle update failed: {result.stderr}")
                return None

            return {"status": "updated", "output": result.stdout}

        except Exception as e:
            logger.error(f"Oracle update error: {e}")
            return None


# Convenience function
async def create_iexec_client(config: Optional[IExecConfig] = None) -> IExecCompute:
    """Create and initialize an iExec compute client"""
    client = IExecCompute(config)
    await client.initialize()
    return client
