from dataclasses import asdict,dataclass
from typing import Dict,List
from .byzantine import QuorumCertificate,digest
@dataclass
class DNAEntry:
    index:int; previous_digest:str; mutation:Dict[str,object]; mutation_digest:str; regional_certificates:List[dict]; global_voters:List[str]; global_quorum:int; entry_digest:str=""
    def __post_init__(self):
        if not self.entry_digest:self.entry_digest=digest({k:v for k,v in asdict(self).items() if k!="entry_digest"})
class OrganismDNA:
    def __init__(self,organism_id,genesis):self.organism_id=organism_id;self.entries=[DNAEntry(0,"0"*64,genesis,digest(genesis),[],[],0)]
    @property
    def head(self):return self.entries[-1]
    def append(self,mutation,certificates,required_regions):
        req=set(required_regions); by={q.scope_id:q for q in certificates if q.phase=="COMMIT"}; md=digest(mutation)
        if not req.issubset(by):raise ValueError("missing regional certificates")
        if any(by[r].command_digest!=md for r in req):raise ValueError("certificate approved another mutation")
        f=(len(req)-1)//3; quorum=2*f+1
        if len(by)<quorum:raise ValueError("insufficient regional quorum")
        e=DNAEntry(len(self.entries),self.head.entry_digest,mutation,md,[asdict(by[r]) for r in sorted(req)],sorted(req),quorum);self.entries.append(e);return e
    def verify(self):
        for i,e in enumerate(self.entries):
            prev="0"*64 if i==0 else self.entries[i-1].entry_digest
            if e.index!=i or e.previous_digest!=prev or digest(e.mutation)!=e.mutation_digest:return False
            if digest({k:v for k,v in asdict(e).items() if k!="entry_digest"})!=e.entry_digest:return False
        return True
