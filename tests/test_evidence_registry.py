import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ncap_p0.organization import (
    ReplicaIdentity, RegionalBFTCommittee, Proposal, sign_proposal,
    build_equivocation_proof, SQLiteOrganismStore, PersistentEvidenceRegistry,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def make_proof():
    identities=[ReplicaIdentity.generate(f"validator-{i}") for i in range(4)]
    committee=RegionalBFTCommittee("region-vision",identities)
    leader=committee.proposer_for(1,0); identity=committee.identities[leader]
    a=Proposal.create("region-vision",1,0,"0"*64,{"value":"A"},leader)
    b=Proposal.create("region-vision",1,0,"0"*64,{"value":"B"},leader)
    proof=build_equivocation_proof(sign_proposal(a,identity),sign_proposal(b,identity),"detector",committee.public)
    return proof, committee.public


class EvidenceRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/"evidence.sqlite3"
        self.reporter=ReplicaIdentity.generate("replica-a"); self.receiver=ReplicaIdentity.generate("replica-b")
        self.proof,self.validators=make_proof()
        self._stores=[]

    def tearDown(self):
        # Fecha qualquer loja que a teste não alcançou fechar (falha de asserção),
        # senão o Windows mantém o arquivo SQLite travado e o cleanup falha.
        for store in self._stores:
            try: store.close()
            except Exception: pass
        self._stores.clear()
        self.tmp.cleanup()

    def registry(self,path,identity,trust):
        store=SQLiteOrganismStore(path); self._stores.append(store)
        return store, PersistentEvidenceRegistry("organism-test",identity.replica_id,store,identity,trust,self.validators,2)

    def test_ncap_event_is_signed_verified_and_persisted(self):
        store_a, reg_a=self.registry(self.path,self.reporter,{self.reporter.replica_id:self.reporter.public_key_bytes})
        envelope=reg_a.publish(self.proof,NOW)
        self.assertEqual(envelope["message_type"],"EQUIVOCATION_PROOF")
        self.assertEqual(store_a.get_evidence(self.proof.proof_digest)["status"],"VERIFIED")
        store_a.close()

    def test_remote_ingest_and_deduplication(self):
        path_a=Path(self.tmp.name)/"a.sqlite3"; path_b=Path(self.tmp.name)/"b.sqlite3"
        sa,ra=self.registry(path_a,self.reporter,{self.reporter.replica_id:self.reporter.public_key_bytes})
        envelope=ra.publish(self.proof,NOW)
        sb,rb=self.registry(path_b,self.receiver,{self.reporter.replica_id:self.reporter.public_key_bytes,self.receiver.replica_id:self.receiver.public_key_bytes})
        _,inserted=rb.ingest(envelope,NOW+timedelta(seconds=1)); self.assertTrue(inserted)
        _,inserted=rb.ingest(envelope,NOW+timedelta(seconds=2)); self.assertFalse(inserted)
        self.assertEqual(len(sb.list_evidence()),1);sa.close();sb.close()

    def test_tampered_envelope_is_rejected_and_not_stored(self):
        pa=Path(self.tmp.name)/"a.sqlite3";pb=Path(self.tmp.name)/"b.sqlite3"
        sa,ra=self.registry(pa,self.reporter,{self.reporter.replica_id:self.reporter.public_key_bytes})
        envelope=ra.publish(self.proof,NOW);envelope["payload"]["accused_id"]="other"
        sb,rb=self.registry(pb,self.receiver,{self.reporter.replica_id:self.reporter.public_key_bytes})
        with self.assertRaises(ValueError):rb.ingest(envelope,NOW+timedelta(seconds=1))
        self.assertEqual(sb.list_evidence(),[]);sa.close();sb.close()

    def test_evidence_survives_restart(self):
        store,reg=self.registry(self.path,self.reporter,{self.reporter.replica_id:self.reporter.public_key_bytes})
        reg.publish(self.proof,NOW);store.close()
        reopened=SQLiteOrganismStore(self.path);record=reopened.get_evidence(self.proof.proof_digest)
        self.assertEqual(record["accused_id"],self.proof.accused_id);self.assertEqual(record["status"],"VERIFIED");reopened.close()

    def test_distinct_confirmers_promote_status(self):
        store,reg=self.registry(self.path,self.reporter,{self.reporter.replica_id:self.reporter.public_key_bytes})
        reg.publish(self.proof,NOW)
        first=reg.confirm(self.proof.proof_digest,"replica-a",NOW+timedelta(seconds=1));self.assertEqual(first["status"],"VERIFIED")
        second=reg.confirm(self.proof.proof_digest,"replica-b",NOW+timedelta(seconds=2));self.assertEqual(second["status"],"CONFIRMED")
        duplicate=reg.confirm(self.proof.proof_digest,"replica-b",NOW+timedelta(seconds=3));self.assertEqual(len(duplicate["confirmers"]),2);store.close()

    def test_filter_by_accused(self):
        store,reg=self.registry(self.path,self.reporter,{self.reporter.replica_id:self.reporter.public_key_bytes})
        reg.publish(self.proof,NOW)
        rows=store.list_evidence(accused_id=self.proof.accused_id);self.assertEqual(len(rows),1);store.close()

if __name__=="__main__":unittest.main()
