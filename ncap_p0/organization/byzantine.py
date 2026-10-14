from __future__ import annotations
import base64, hashlib, json
from dataclasses import asdict, dataclass
from typing import Dict, Iterable, List
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from .identity import ReplicaIdentity

def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

@dataclass
class ConsensusPolicy:
    base_timeout_ms:int=50; regional_scale_ms:int=10; global_scale_ms:int=40; maximum_validators_per_committee:int=31
    def timeout_ms(self,n:int,regional:bool=True)->int:
        return self.base_timeout_ms+(self.regional_scale_ms if regional else self.global_scale_ms)*max(0,n-1)

@dataclass
class Proposal:
    proposal_id:str; scope_id:str; height:int; round:int; parent_digest:str; command:Dict[str,object]; proposer_id:str; command_digest:str
    @classmethod
    def create(cls,scope_id,height,round,parent_digest,command,proposer_id):
        return cls(f"proposal-{uuid4()}",scope_id,height,round,parent_digest,command,proposer_id,digest(command))
    def sign_bytes(self,phase):
        return json.dumps({"phase":phase,"proposal_id":self.proposal_id,"scope_id":self.scope_id,"height":self.height,"round":self.round,"parent_digest":self.parent_digest,"command_digest":self.command_digest},sort_keys=True,separators=(",",":")).encode()

@dataclass
class Vote:
    proposal_id:str; phase:str; voter_id:str; region_id:str; height:int; round:int; command_digest:str; signature:str

@dataclass
class QuorumCertificate:
    proposal_id:str; scope_id:str; phase:str; height:int; round:int; command_digest:str; voters:List[str]; signatures:Dict[str,str]; fault_bound:int; quorum_size:int; certificate_digest:str=""
    def __post_init__(self):
        if not self.certificate_digest:self.certificate_digest=digest({k:v for k,v in asdict(self).items() if k!="certificate_digest"})

class RegionalBFTCommittee:
    """Laboratory BFT committee; not a production or formally verified engine."""
    def __init__(self,region_id:str,identities:Iterable[ReplicaIdentity],policy:ConsensusPolicy|None=None):
        ids=list(identities); self.region_id=region_id; self.policy=policy or ConsensusPolicy()
        if len(ids)<4: raise ValueError("BFT committee requires at least 4 validators")
        if len(ids)>self.policy.maximum_validators_per_committee: raise ValueError("committee too large")
        self.identities={i.replica_id:i for i in ids}; self.public={i.replica_id:i.public_key_bytes for i in ids}
        self.fault_bound=(len(ids)-1)//3; self.quorum_size=2*self.fault_bound+1; self.locked={}; self.committed={}
    @property
    def timeout_ms(self): return self.policy.timeout_ms(len(self.identities),True)
    def proposer_for(self,height,round):
        m=sorted(self.identities); return m[(height+round)%len(m)]
    def validate(self,p):
        if p.scope_id!=self.region_id or p.proposer_id!=self.proposer_for(p.height,p.round) or p.command_digest!=digest(p.command): raise ValueError("invalid proposal")
        if p.height in self.locked and self.locked[p.height]!=p.command_digest: raise ValueError("locked conflicting value")
    def vote(self,p,phase,voter):
        self.validate(p)
        if phase not in {"PREPARE","COMMIT"}: raise ValueError("invalid phase")
        sig=base64.b64encode(self.identities[voter].private_key.sign(p.sign_bytes(phase))).decode()
        return Vote(p.proposal_id,phase,voter,self.region_id,p.height,p.round,p.command_digest,sig)
    def verify(self,p,v):
        try:
            if v.voter_id not in self.public or v.region_id!=self.region_id or v.proposal_id!=p.proposal_id or v.command_digest!=p.command_digest:return False
            Ed25519PublicKey.from_public_bytes(self.public[v.voter_id]).verify(base64.b64decode(v.signature),p.sign_bytes(v.phase)); return True
        except Exception:return False
    def certificate(self,p,phase,votes):
        unique={v.voter_id:v for v in votes if v.phase==phase and self.verify(p,v)}
        if len(unique)<self.quorum_size: raise ValueError("insufficient distinct valid votes")
        qc=QuorumCertificate(p.proposal_id,self.region_id,phase,p.height,p.round,p.command_digest,sorted(unique),{k:v.signature for k,v in unique.items()},self.fault_bound,self.quorum_size)
        if phase=="PREPARE":self.locked[p.height]=p.command_digest
        elif self.locked.get(p.height)==p.command_digest:self.committed[p.height]=qc
        else:raise ValueError("cannot commit unlocked value")
        return qc
    def run_honest_round(self,p):
        self.certificate(p,"PREPARE",[self.vote(p,"PREPARE",x) for x in self.identities])
        return self.certificate(p,"COMMIT",[self.vote(p,"COMMIT",x) for x in self.identities])

@dataclass
class ViewChangeVote:
    scope_id:str; height:int; new_round:int; voter_id:str; locked_digest:str|None; signature:str

@dataclass
class NewViewCertificate:
    scope_id:str; height:int; new_round:int; new_leader:str; voters:List[str]; highest_locked_digest:str|None; quorum_size:int; certificate_digest:str=""
    def __post_init__(self):
        if not self.certificate_digest:self.certificate_digest=digest({k:v for k,v in asdict(self).items() if k!="certificate_digest"})

class ByzantineLeaderBehavior:
    HONEST="HONEST"; SILENT="SILENT"; EQUIVOCATING="EQUIVOCATING"; INVALID="INVALID"

class RegionalRoundManager:
    """Round/view manager for the laboratory regional committee."""
    def __init__(self,committee:RegionalBFTCommittee,height:int,parent_digest:str):
        self.committee=committee;self.height=height;self.parent_digest=parent_digest;self.round=0;self.view_changes=[];self.new_views=[];self.equivocation_proofs=[]
    @property
    def leader(self):return self.committee.proposer_for(self.height,self.round)
    def _view_bytes(self,new_round,locked_digest):
        return json.dumps({"scope_id":self.committee.region_id,"height":self.height,"new_round":new_round,"locked_digest":locked_digest},sort_keys=True,separators=(",",":")).encode()
    def request_view_change(self,voter_id,new_round=None):
        target=self.round+1 if new_round is None else new_round
        if target<=self.round:raise ValueError("new round must advance")
        locked=self.committee.locked.get(self.height)
        sig=base64.b64encode(self.committee.identities[voter_id].private_key.sign(self._view_bytes(target,locked))).decode()
        vote=ViewChangeVote(self.committee.region_id,self.height,target,voter_id,locked,sig);self.view_changes.append(vote);return vote
    def verify_view_change(self,v):
        try:
            if v.scope_id!=self.committee.region_id or v.height!=self.height or v.voter_id not in self.committee.public:return False
            Ed25519PublicKey.from_public_bytes(self.committee.public[v.voter_id]).verify(base64.b64decode(v.signature),self._view_bytes(v.new_round,v.locked_digest));return True
        except Exception:return False
    def install_new_view(self,new_round,votes):
        unique={v.voter_id:v for v in votes if v.new_round==new_round and self.verify_view_change(v)}
        if len(unique)<self.committee.quorum_size:raise ValueError("insufficient view-change quorum")
        locks={v.locked_digest for v in unique.values() if v.locked_digest}
        if len(locks)>1:raise ValueError("conflicting locks in view-change certificate")
        self.round=new_round
        cert=NewViewCertificate(self.committee.region_id,self.height,new_round,self.leader,sorted(unique),next(iter(locks),None),self.committee.quorum_size)
        self.new_views.append(cert);return cert
    def on_timeout(self):
        target=self.round+1;votes=[self.request_view_change(v,target) for v in sorted(self.committee.identities)];return self.install_new_view(target,votes)
    def propose(self,command):return Proposal.create(self.committee.region_id,self.height,self.round,self.parent_digest,command,self.leader)
    def execute(self,command,behavior=ByzantineLeaderBehavior.HONEST):
        if behavior==ByzantineLeaderBehavior.SILENT:raise TimeoutError("leader produced no proposal")
        proposal=self.propose(command)
        if behavior==ByzantineLeaderBehavior.INVALID:
            proposal.command_digest="0"*64
        if behavior==ByzantineLeaderBehavior.EQUIVOCATING:
            conflicting=Proposal.create(self.committee.region_id,self.height,self.round,self.parent_digest,{**command,"equivocation":True},self.leader)
            identity=self.committee.identities[self.leader]
            first=sign_proposal(proposal,identity);second=sign_proposal(conflicting,identity)
            proof=build_equivocation_proof(first,second,"regional-round-manager",self.committee.public)
            self.equivocation_proofs.append(proof)
            return {"equivocation":[proposal,conflicting],"proof":proof,"committed":False}
        qc=self.committee.run_honest_round(proposal);return {"proposal":proposal,"certificate":qc,"committed":True}
    def execute_with_recovery(self,command,behavior):
        try:
            result=self.execute(command,behavior)
            if result.get("equivocation"):
                self.on_timeout();return self.execute(command,ByzantineLeaderBehavior.HONEST)
            return result
        except (TimeoutError,ValueError):
            self.on_timeout();return self.execute(command,ByzantineLeaderBehavior.HONEST)

@dataclass
class SignedProposal:
    proposal: Proposal
    signer_id: str
    signature: str

    def signing_bytes(self) -> bytes:
        return json.dumps({
            "proposal_id": self.proposal.proposal_id,
            "scope_id": self.proposal.scope_id,
            "height": self.proposal.height,
            "round": self.proposal.round,
            "parent_digest": self.proposal.parent_digest,
            "command_digest": self.proposal.command_digest,
            "proposer_id": self.proposal.proposer_id,
        }, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass
class EquivocationProof:
    scope_id: str
    height: int
    round: int
    accused_id: str
    first: SignedProposal
    second: SignedProposal
    detected_by: str
    proof_digest: str = ""

    def __post_init__(self) -> None:
        if not self.proof_digest:
            self.proof_digest = digest({
                "scope_id": self.scope_id,
                "height": self.height,
                "round": self.round,
                "accused_id": self.accused_id,
                "first_proposal_id": self.first.proposal.proposal_id,
                "first_digest": self.first.proposal.command_digest,
                "first_signature": self.first.signature,
                "second_proposal_id": self.second.proposal.proposal_id,
                "second_digest": self.second.proposal.command_digest,
                "second_signature": self.second.signature,
                "detected_by": self.detected_by,
            })


def sign_proposal(proposal: Proposal, identity: ReplicaIdentity) -> SignedProposal:
    signed = SignedProposal(proposal, identity.replica_id, "")
    signed.signature = base64.b64encode(identity.private_key.sign(signed.signing_bytes())).decode("ascii")
    return signed


def verify_signed_proposal(signed: SignedProposal, public_keys: Dict[str, bytes]) -> bool:
    proposal = signed.proposal
    if signed.signer_id != proposal.proposer_id or signed.signer_id not in public_keys:
        return False
    if proposal.command_digest != digest(proposal.command):
        return False
    try:
        Ed25519PublicKey.from_public_bytes(public_keys[signed.signer_id]).verify(
            base64.b64decode(signed.signature, validate=True), signed.signing_bytes()
        )
        return True
    except Exception:
        return False


def build_equivocation_proof(first: SignedProposal, second: SignedProposal,
                              detected_by: str, public_keys: Dict[str, bytes]) -> EquivocationProof:
    a, b = first.proposal, second.proposal
    if not verify_signed_proposal(first, public_keys) or not verify_signed_proposal(second, public_keys):
        raise ValueError("invalid proposal signature")
    if first.signer_id != second.signer_id:
        raise ValueError("proposals were signed by different identities")
    if (a.scope_id, a.height, a.round) != (b.scope_id, b.height, b.round):
        raise ValueError("proposals do not occupy the same consensus slot")
    if a.command_digest == b.command_digest:
        raise ValueError("identical values do not prove equivocation")
    return EquivocationProof(a.scope_id, a.height, a.round, first.signer_id,
                             first, second, detected_by)


def verify_equivocation_proof(proof: EquivocationProof, public_keys: Dict[str, bytes]) -> bool:
    try:
        rebuilt = build_equivocation_proof(proof.first, proof.second, proof.detected_by, public_keys)
        return (
            rebuilt.scope_id == proof.scope_id
            and rebuilt.height == proof.height
            and rebuilt.round == proof.round
            and rebuilt.accused_id == proof.accused_id
            and rebuilt.proof_digest == proof.proof_digest
        )
    except ValueError:
        return False
