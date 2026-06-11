# Firewall and Network Exposure

## Current state (1.0.0-rc.1)

`sage-api.service` listens on `0.0.0.0:8888` on the host. The Docker `blog-nginx` container that fronts Sage at `https://lizhiqi.site/sage/` lives on a different Docker network (`172.23.0.0/16`) than the host bridge (`172.17.0.0/16`). `host.docker.internal` is not resolvable inside that container, so binding `sage-api` to `127.0.0.1` would cause every production request to 502.

In practice the production traffic works because `sage-api` accepts traffic on every interface and the container can route to the host's NIC. The downside is that **port 8888 is also reachable from anything else on the host network**, which is a wider blast radius than we want for a service that holds JWT signing keys, COS credentials, and the LLM API key.

## Short-term mitigation (rc.1)

Restrict access to port 8888 at the network perimeter:

1. **Cloud security group** (recommended): in the ECS / VM security group, allow inbound 8888 only from the Docker bridge CIDR (`172.17.0.0/16` and `172.23.0.0/16`) and the loopback address. Drop the default `0.0.0.0/0` rule.
2. **Host firewall** (fallback): if the security group is shared with other workloads, add a UFW rule on the host:
   ```bash
   sudo ufw allow from 172.17.0.0/16 to any port 8888
   sudo ufw allow from 172.23.0.0/16 to any port 8888
   sudo ufw deny 8888
   sudo ufw reload
   ```
3. **Verify**: from any host outside the trusted networks, `curl --max-time 3 http://<host-ip>:8888/` should time out or be refused.

## Long-term plan (1.0.0-rc.2)

Move `sage-api` and `sage-worker` into containers that share the `blog-nginx` Docker network. Concretely:

1. Author a `Dockerfile.backend` that installs the project via `uv` and runs `uvicorn sage.main:app --host 0.0.0.0 --port 8888` and `python -m sage.modules.knowledge.worker` respectively.
2. Add a `docker-compose.sage.yml` that joins the existing `blog-nginx` network (`172.23.0.0/16`).
3. Drop the host-level `sage-api.service` and `sage-worker.service`; replace with container lifecycle managed by the same compose file.
4. No host port is published; only the `blog-nginx` container can reach `sage-api` over the shared network. The host firewall entry can be removed.

Once that lands, `0.0.0.0:8888` on the host is gone entirely, and `127.0.0.1` becomes irrelevant to the network topology.

## Verification commands

```bash
# Listening sockets
ss -ltnp | grep 8888
# Expect: 0.0.0.0:8888 (rc.1) or empty (rc.2, after containerisation)

# Production reach via the public URL
curl -sS -o /dev/null -w "%{http_code}\n" https://lizhiqi.site/sage/api/v1/auth/me
# Expect: 401

# Local health
curl -sS http://127.0.0.1:8888/ | head -3

# Cross-Docker-network probe (should work in rc.1)
docker exec blog-nginx sh -c "wget -qO- --timeout=3 http://172.17.0.1:8888/ 2>/dev/null | head -1 || echo 'unreachable'"
```
