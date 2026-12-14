#!/usr/bin/env python3
"""Stand-in for the customer's identity provider.

A real identity provider signs the person's token. In the lab, the gateway and
this script share one HMAC key, and the key is held here, not by the agent.
This script runs in its own container, prints one token, and exits. The agent
receives that token and nothing else.

Usage: mint_person_token.py <person> <group>
"""
from __future__ import annotations

import os
import sys

from gateway.tokens import mint_user_assertion

if len(sys.argv) != 3:
    sys.exit("usage: mint_person_token.py <person> <group>")
audience = os.environ.get("GATEWAY_AUDIENCE", "pay-gateway")
sys.stdout.write(mint_user_assertion(sys.argv[1], [sys.argv[2]], audience, os.environ["IDP_JWT_SECRET"]))
