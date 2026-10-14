import unittest
from ncap_p0.organization import ReplicaIdentity,ConsensusPolicy,Proposal,RegionalBFTCommittee,OrganismDNA

def committee(region,n=4):return RegionalBFTCommittee(region,[ReplicaIdentity.generate(f"{region}-v{i}") for i in range(n)])
class ByzantineTests(unittest.TestCase):
 def test_n4_tolerates_one_missing_vote(self):
  c=committee("region-a"); cmd={"op":"set","x":1}; p=Proposal.create(c.region_id,1,0,"0"*64,cmd,c.proposer_for(1,0))
  voters=sorted(c.identities)[:3]; c.certificate(p,"PREPARE",[c.vote(p,"PREPARE",v) for v in voters]); qc=c.certificate(p,"COMMIT",[c.vote(p,"COMMIT",v) for v in voters]); self.assertEqual(qc.quorum_size,3)
 def test_two_votes_cannot_commit_n4(self):
  c=committee("region-a"); p=Proposal.create(c.region_id,1,0,"0"*64,{"x":1},c.proposer_for(1,0))
  with self.assertRaises(ValueError):c.certificate(p,"PREPARE",[c.vote(p,"PREPARE",v) for v in list(c.identities)[:2]])
 def test_tampered_vote_rejected(self):
  c=committee("region-a"); p=Proposal.create(c.region_id,1,0,"0"*64,{"x":1},c.proposer_for(1,0));v=c.vote(p,"PREPARE",next(iter(c.identities)));v.signature="AAAA";self.assertFalse(c.verify(p,v))
 def test_lock_rejects_conflicting_value_same_height(self):
  c=committee("region-a"); p=Proposal.create(c.region_id,1,0,"0"*64,{"x":1},c.proposer_for(1,0));c.certificate(p,"PREPARE",[c.vote(p,"PREPARE",v) for v in c.identities]);q=Proposal.create(c.region_id,1,1,"0"*64,{"x":2},c.proposer_for(1,1));self.assertRaises(ValueError,c.validate,q)
 def test_timeout_grows_with_committee(self):
  self.assertGreater(committee("b",7).timeout_ms,committee("a",4).timeout_ms)
class DNATests(unittest.TestCase):
 def test_dna_accepts_region_certificates(self):
  mutation={"rule":"general_capacity","minimum":.2}; certs=[]
  for r in ["region-a","region-b","region-c","region-d"]:
   c=committee(r);p=Proposal.create(r,1,0,"0"*64,mutation,c.proposer_for(1,0));certs.append(c.run_honest_round(p))
  dna=OrganismDNA("organism-test",{"version":1});e=dna.append(mutation,certs,["region-a","region-b","region-c","region-d"]);self.assertEqual(e.global_quorum,3);self.assertTrue(dna.verify())
 def test_dna_rejects_missing_region_certificate(self):
  m={"x":1};c=committee("region-a");p=Proposal.create("region-a",1,0,"0"*64,m,c.proposer_for(1,0));qc=c.run_honest_round(p)
  with self.assertRaises(ValueError):OrganismDNA("o",{"v":1}).append(m,[qc],["region-a","region-b"])
 def test_dna_tampering_detected(self):
  dna=OrganismDNA("o",{"v":1});dna.entries[0].mutation["v"]=2;self.assertFalse(dna.verify())
if __name__=="__main__":unittest.main()
