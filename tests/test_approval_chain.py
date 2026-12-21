"""Approval, write replay, and two-hop delegation."""
from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path

from decimal import Decimal

from cryptography.hazmat.primitives.asymmetric import rsa

from gateway.approval import deny_approval, digest_of, open_approval, take_approval
from gateway.replay import consume_write, write_seen
from gateway.tokens import (
    actor_chain,
    authorize_exchange,
    issue_obo,
    read_prior_obo,
    read_subject_token,
    verify_obo,
)

AP = "spiffe://syndic.example/workload/ap-agent"
PLANNER = "spiffe://syndic.example/workload/planner-agent"
NOTES = "spiffe://syndic.example/workload/notes-bot"


def _rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


class DelegationChainTests(unittest.TestCase):
    def setUp(self) -> None:
        self.key = _rsa_key()

    def test_second_hop_nests_the_prior_actor(self) -> None:
        first = issue_obo("alice", PLANNER, ["accounts-payable"], "syndic", self.key)
        claims, err = read_prior_obo(first, self.key.public_key(), "syndic")
        self.assertIsNone(err)
        self.assertEqual(
            authorize_exchange(claims, AP, "syndic", resource_audience="syndic"),
            None,
        )
        second = issue_obo(
            "alice", AP, ["accounts-payable"], "syndic", self.key, prior_act=claims["act"],
        )
        nested, err = verify_obo(second, self.key.public_key(), "syndic")
        self.assertIsNone(err)
        self.assertEqual(nested["sub"], "alice")
        self.assertEqual(actor_chain(nested), [AP, PLANNER])
        self.assertTrue(nested.get("jti"))

    def test_person_reader_still_refuses_an_exchanged_token(self) -> None:
        token = issue_obo("alice", AP, ["accounts-payable"], "syndic", self.key)
        _claims, err = read_subject_token(token, "lab", self.key.public_key(), "pay-gateway")
        self.assertEqual(err, "token has already been exchanged")

    def test_same_actor_cannot_hop_again(self) -> None:
        first = issue_obo("alice", AP, ["accounts-payable"], "syndic", self.key)
        claims, err = verify_obo(first, self.key.public_key(), "syndic")
        self.assertIsNone(err)
        self.assertEqual(
            authorize_exchange(claims, AP, "syndic", resource_audience="syndic"),
            "actor is already in the delegation chain",
        )

    def test_third_hop_is_refused(self) -> None:
        first = issue_obo("alice", PLANNER, ["accounts-payable"], "syndic", self.key)
        hop1, _err = verify_obo(first, self.key.public_key(), "syndic")
        second = issue_obo(
            "alice", AP, ["accounts-payable"], "syndic", self.key, prior_act=hop1["act"],
        )
        hop2, err = verify_obo(second, self.key.public_key(), "syndic")
        self.assertIsNone(err)
        self.assertEqual(
            authorize_exchange(hop2, NOTES, "syndic", resource_audience="syndic"),
            "delegation depth exceeded",
        )


class ApprovalAndReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        os.environ["APPROVAL_PATH"] = str(root / "approvals.json")
        os.environ["WRITE_JTI_PATH"] = str(root / "used_writes.json")
        self.values = {"vendor": "northwind", "amount": 640, "po_id": 900, "invoice_id": 4416}

    def tearDown(self) -> None:
        self.folder.cleanup()

    def test_approval_binds_person_actor_tool_fields_and_token(self) -> None:
        pending = open_approval("alice", AP, "record_invoice", self.values, "jti-1")
        self.assertEqual(pending["digest"], digest_of("record_invoice", self.values))
        self.assertIsNone(take_approval(pending["approval_id"], "alice", AP, "record_invoice", self.values, "jti-1"))
        self.assertEqual(
            take_approval(pending["approval_id"], "alice", AP, "record_invoice", self.values, "jti-1"),
            "approval was already used",
        )

    def test_changed_fields_or_token_are_refused(self) -> None:
        pending = open_approval("alice", AP, "record_invoice", self.values, "jti-1")
        changed = dict(self.values)
        changed["amount"] = 641
        self.assertEqual(
            take_approval(pending["approval_id"], "alice", AP, "record_invoice", changed, "jti-1"),
            "approval does not match these fields",
        )
        other = open_approval("alice", AP, "record_invoice", self.values, "jti-1")
        self.assertEqual(
            take_approval(other["approval_id"], "alice", AP, "record_invoice", self.values, "jti-2"),
            "approval does not match this token",
        )

    def test_deny_and_expiry(self) -> None:
        pending = open_approval("alice", AP, "record_invoice", self.values, "jti-1")
        self.assertIsNone(deny_approval(pending["approval_id"], "alice", AP))
        self.assertEqual(
            take_approval(pending["approval_id"], "alice", AP, "record_invoice", self.values, "jti-1"),
            "approval was denied",
        )

    def test_write_jti_is_single_use(self) -> None:
        self.assertIsNone(consume_write("jti-write"))
        self.assertTrue(write_seen("jti-write"))
        self.assertEqual(consume_write("jti-write"), "this write token was already used")
        self.assertIsNone(consume_write("jti-other"))

    def test_decimal_amount_is_stored(self) -> None:
        values = {"vendor": "northwind", "amount": Decimal("210"), "po_id": 900, "invoice_id": 4418}
        pending = open_approval("alice", AP, "record_invoice", values, "jti-dec")
        self.assertEqual(pending["digest"], digest_of("record_invoice", values))
        self.assertIsNone(take_approval(pending["approval_id"], "alice", AP, "record_invoice", values, "jti-dec"))

    def test_expired_approval_is_refused(self) -> None:
        pending = open_approval("alice", AP, "record_invoice", self.values, "jti-1")
        path = Path(os.environ["APPROVAL_PATH"])
        store = __import__("json").loads(path.read_text())
        store[pending["approval_id"]]["expires"] = int(time.time()) - 1
        path.write_text(__import__("json").dumps(store))
        self.assertEqual(
            take_approval(pending["approval_id"], "alice", AP, "record_invoice", self.values, "jti-1"),
            "approval expired",
        )
