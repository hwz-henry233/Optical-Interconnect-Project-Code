"""Timing-only 1F1B DAG and collective schedules, with no injected overlap.

One serial GPU resource per rank handles forward, backward, reduction and
optimizer work. Transfer completion means reception of the final byte.
Ring/halving-doubling payload volumes and dependencies are explicit; tensor
values are not numerically reduced. No embeddings/output-head imbalance.
"""
import csv
import json
from collections import Counter, deque
from pathlib import Path

class Graph:
    def __init__(self): self.rows=[]; self.names=set()
    def add(self,name,kind,rank,dst=-1,size=0,ns=0,deps=()):
        assert name not in self.names
        self.names.add(name)
        self.rows.append(dict(name=name,type=kind,rank=rank,dst=dst,bytes=int(size),duration_ns=ns,
                              deps=list(dict.fromkeys(x for x in deps if x is not None))))
        return name
    def save(self,path):
        index={r['name']:i for i,r in enumerate(self.rows)}
        degree=[]; children=[[] for _ in self.rows]
        for i,r in enumerate(self.rows):
            degree.append(len(r['deps']))
            for dep in r['deps']:
                assert dep in index, dep
                children[index[dep]].append(i)
        ready=deque(i for i,d in enumerate(degree) if d==0);seen=0
        while ready:
            i=ready.popleft();seen+=1
            for j in children[i]:
                degree[j]-=1
                if degree[j]==0: ready.append(j)
        assert seen==len(self.rows),'Dependency cycle'
        with Path(path).open('w') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(['id','name','type','rank','dst','bytes','duration_ns','deps'])
            for i,r in enumerate(self.rows):
                w.writerow([i,r['name'],r['type'],r['rank'],r['dst'],r['bytes'],
                            f"{r['duration_ns']:.6f}",';'.join(str(index[d]) for d in r['deps']) or '-'])

def collective(g,prefix,ranks,size,algorithm,release=None,reduction_ns=None,reduction_Bps=None):
    n=len(ranks);assert n&(n-1)==0 and size%n==0
    prev=release or [None]*n
    if algorithm=='ring':
        steps=[(size//n,True,None)]*(n-1)+[(size//n,False,None)]*(n-1)
    else:
        assert algorithm=='halving_doubling'
        steps=[];d=n//2
        while d: steps.append((size*d//n,True,d));d//=2
        d=1
        while d<n: steps.append((size*d//n,False,d));d*=2
    for step,(chunk,reduce,xor) in enumerate(steps):
        sends=[]
        for i,rank in enumerate(ranks):
            target=(i+1)%n if xor is None else i^xor
            sends.append(g.add(f'{prefix}_step{step}_send{i}','send',rank,ranks[target],chunk,deps=[prev[i]]))
        following=[]
        for i,rank in enumerate(ranks):
            sender=(i-1)%n if xor is None else i^xor
            cost=(reduction_ns if reduction_ns is not None else 3*chunk/reduction_Bps*1e9) if reduce else 0
            following.append(g.add(f'{prefix}_step{step}_done{i}',
                'reduce' if reduce else 'barrier',rank,ns=cost,deps=[sends[i],sends[sender]]))
        prev=following
    return prev

def calibration_graph(kind,algorithm='ring',size=8*1024*1024,reduction_ns=0):
    g=Graph()
    if kind=='collective': collective(g,'dp',list(range(8)),size,algorithm,reduction_ns=reduction_ns)
    elif kind=='tiny':
        first=g.add('first','compute',0,ns=100)
        send=g.add('pp','send',0,1,8192,deps=[first])
        g.add('dependent','compute',1,ns=200,deps=[send])
        g.add('independent','compute',2,ns=1000)
    elif kind=='serial':
        g.add('one','compute',0,ns=100)
        g.add('two','compute',0,ns=200)
    else: raise ValueError(kind)
    return g

def training_graph(stats,algorithm='ring',pp=4,dp=8,microbatches=16,blocks=10):
    g=Graph()
    forward=stats['block_fw_time']*1e9
    backward=(stats['block_re_time']+stats['block_agrad_time']+stats['block_wgrad_time'])*1e9
    payload=stats['block_fw_pp_size'];bucket=stats['block_dp_size']
    last_by_rank={}
    for replica in range(dp):
        for stage in range(pp):
            rank=replica*pp+stage
            warmup=min(pp-stage-1,microbatches)
            phases=[('F',m) for m in range(warmup)]
            for m in range(microbatches-warmup): phases.extend([('F',m+warmup),('B',m)])
            phases.extend(('B',m) for m in range(microbatches-warmup,microbatches))
            previous=None
            for phase,m in phases:
                for b in (range(blocks) if phase=='F' else reversed(range(blocks))):
                    deps=[previous]
                    if phase=='F' and b==0 and stage>0: deps.append(f'ppF_r{rank-1}_m{m}')
                    if phase=='B':
                        deps.append(f'F_r{rank}_m{m}_b{b}')
                        if b==blocks-1 and stage<pp-1: deps.append(f'ppB_r{rank+1}_m{m}')
                    previous=g.add(f'{phase}_r{rank}_m{m}_b{b}','compute',rank,
                                   ns=forward if phase=='F' else backward,deps=deps)
                if phase=='F' and stage<pp-1:
                    g.add(f'ppF_r{rank}_m{m}','send',rank,rank+1,payload,deps=[previous])
                if phase=='B' and stage>0:
                    g.add(f'ppB_r{rank}_m{m}','send',rank,rank-1,payload,deps=[previous])
            last_by_rank[rank]=previous
    collectives={r:[] for r in range(pp*dp)}
    for stage in range(pp):
        ranks=[r*pp+stage for r in range(dp)]
        for b in range(blocks):
            release=[f'B_r{r}_m{microbatches-1}_b{b}' for r in ranks]
            # Scenario: 2 reads + 1 write at 90% of 2048 GB/s HBM bandwidth.
            # Reduction competes for the same serial GPU compute resource.
            ends=collective(g,f'dp_s{stage}_b{b}',ranks,bucket,algorithm,release,
                            reduction_Bps=2048e9*.9)
            for r,end in zip(ranks,ends): collectives[r].append(end)
    for rank in range(pp*dp):
        g.add(f'optimizer_r{rank}','compute',rank,ns=blocks*stats['block_optim_time']*1e9,
              deps=[last_by_rank[rank]]+collectives[rank])
    return g

def check_results(graph_path,stats_path):
    graph=list(csv.DictReader(open(graph_path)))
    stats=list(csv.DictReader(open(stats_path)))
    assert len(stats)==len(graph)
    stats={int(r['id']):r for r in stats}
    occupied={}
    for i,t in enumerate(graph):
        row=stats[i];start=float(row['start_ns']);finish=float(row['finish_ns'])
        assert row['complete']=='1' and finish>=start
        assert row['name']==t['name'] and row['bytes']==t['bytes']
        for d in [] if t['deps']=='-' else t['deps'].split(';'):
            assert start+.002>=float(stats[int(d)]['finish_ns']), (i,d,'early start')
        if t['type'] in ['compute','reduce']:
            assert abs(finish-start-float(t['duration_ns']))<.003
            occupied.setdefault(t['rank'],[]).append((start,finish))
    for intervals in occupied.values():
        intervals.sort()
        for a,b in zip(intervals,intervals[1:]): assert a[1]<=b[0]+.002,'GPU overlap'
    return dict(tasks=len(stats),iteration_ns=max(float(t['finish_ns']) for t in stats.values()),
                send_bytes=sum(int(t['bytes']) for t in graph if t['type']=='send'),
                dependency_checks='pass',serial_gpu_checks='pass')
