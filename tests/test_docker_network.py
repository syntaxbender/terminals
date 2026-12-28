import unittest
from unittest.mock import AsyncMock, patch

from machines.backends.docker import DockerBackend
from machines.config import settings


class DockerRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def address(self, mode, networks, configured="workspaces", *, ports=None, spec=None):
        info = {
            "HostConfig": {"NetworkMode": mode},
            "NetworkSettings": {"Networks": {n: {} for n in networks}, "Ports": ports},
        }
        container = AsyncMock()
        container.show.return_value = info
        with patch.object(settings, "docker_network", configured), patch.object(
            settings, "docker_host", "engine"
        ):
            result = await DockerBackend()._extract_instance_info(container, "worker-1", "test-key", spec)
        return result["host"], result["port"]

    async def test_compatibility_bridge_with_configured_membership(self):
        for mode in ("bridge", "default", ""):
            with self.subTest(mode=mode):
                self.assertEqual(await self.address(mode, ["workspaces"]), ("worker-1", 8000))

    async def test_docker_named_network(self):
        self.assertEqual(await self.address("custom", ["custom"]), ("worker-1", 8000))

    async def test_do_not_infer_membership_from_an_unrelated_network(self):
        for mode in ("bridge", "default", "host", "none"):
            with self.subTest(mode=mode):
                bound = {"8000/tcp": [{"HostPort": "32101"}]}
                self.assertEqual(await self.address(mode, ["other"], ports=bound), ("engine", 32101))

    async def test_builtin_networks_and_unconfigured_podman_default(self):
        for network in ("bridge", "default", "none", "host", "container:other", ""):
            with self.subTest(network=network):
                self.assertEqual(await self.address("bridge", [network, "podman"], network), ("engine", 8000))

    async def test_worker_specific_networks(self):
        for network, host in (("net-worker-1", "worker-1"), ("net-worker-2", "engine")):
            result = await self.address("bridge", [network], "net-{workload}")
            self.assertEqual(result, (host, 8000))

    async def test_configured_pool_and_network_profile(self):
        self.assertEqual(await self.address("bridge", ["b"], "a, b"), ("worker-1", 8000))
        with patch.object(settings, "network_profiles", {"lab": {"docker_network": "lab1, lab2"}}):
            spec = {"network_profile": "lab"}
            self.assertEqual(await self.address("bridge", ["lab1"], spec=spec), ("worker-1", 8000))
            self.assertEqual(await self.address("bridge", ["workspaces"], spec=spec), ("engine", 8000))
