#!/usr/bin/env python3
"""Effective resistance analysis directly on the assembled PEX deck."""
import re, sys, collections
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve

def load_deck(path):
    txt=open(path).read()
    lines=[]
    for line in txt.splitlines():
        if line.startswith('+') and lines: lines[-1]+=' '+line[1:]
        else: lines.append(line)
    resistors=[]
    mos=[]
    rppd=None
    for line in lines:
        m=re.match(r'^R\S*\s+(\S+)\s+(\S+)\s+([\d.eE+-]+)',line)
        if m: resistors.append((m.group(1),m.group(2),float(m.group(3))))
        m=re.match(r'^X(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(sg13_hv_[np]mos)\s+.*?w=([\d.]+)u\s+l=([\d.]+)u',line)
        if m: mos.append(dict(x=m.group(1),d=m.group(2),g=m.group(3),s=m.group(4),model=m.group(6),w=float(m.group(7)),l=float(m.group(8))))
        m=re.match(r'^X\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+rppd\s',line)
        if m and rppd is None: rppd=(m.group(1),m.group(2))
    return resistors,mos,rppd

def base(n): return n.split('.')[0]

def build_solver(resistors):
    idx={}
    def nid(n):
        if n not in idx: idx[n]=len(idx)
        return idx[n]
    rows=[];cols=[];vals=[]
    for a,b,r in resistors:
        if r==0: r=1e-9
        g=1.0/r
        ia,ib=nid(a),nid(b)
        rows += [ia,ib,ia,ib]; cols += [ia,ib,ib,ia]
        vals += [g,g,-g,-g]
    N=len(idx)
    # gmin leak to ground on every node: breaks singular islands, negligible vs ohm-scale mesh
    for n,i in idx.items():
        rows.append(i); cols.append(i); vals.append(1e-9)
    G=sparse.csr_matrix((vals,(rows,cols)),shape=(N,N))
    return G,idx

def reff_parallel(G,idx,src,sinks):
    """R_eff between src node and the parallel combination of sink nodes."""
    # merge sinks into supernode with huge mutual conductance
    Gm=G.tolil()
    s0=sinks[0]
    big=1e9
    for s in set(sinks):
        if s==s0: continue
        i,j=idx[s],idx[s0]
        Gm[i,i]+=big; Gm[j,j]+=big; Gm[i,j]-=big; Gm[j,i]-=big
    Gm=Gm.tocsr()
    i_src,i_sink=idx[src],idx[s0]
    N=G.shape[0]
    b=np.zeros(N); b[i_src]=1.0
    keep=[i for i in range(N) if i!=i_sink]
    x=spsolve(Gm[keep][:,keep],b[keep])
    return x[keep.index(i_src)]

def analyze(path,label):
    resistors,mos,rppd=load_deck(path)
    G,idx=build_solver(resistors)
    drvr=base(rppd[0])
    # driver devices: drains on driver net
    dn=[d for d in mos if base(d['d'])==drvr and d['model']=='sg13_hv_nmos']
    dp=[d for d in mos if base(d['d'])==drvr and d['model']=='sg13_hv_pmos']
    def present(nodes): return [n for n in nodes if n in idx]
    out={'label':label}
    rppd_in=rppd[0]; rppd_out=rppd[1]
    out['rppd_in']=rppd_in; out['rppd_out']=rppd_out
    if rppd_in not in idx or rppd_out not in idx:
        out['error']='rppd nodes missing in mesh'; return out
    out['R_rppd_to_drvp']=round(reff_parallel(G,idx,rppd_in,present([d['d'] for d in dp])),2)
    out['R_rppd_to_drvn']=round(reff_parallel(G,idx,rppd_in,present([d['d'] for d in dn])),2)
    out['R_vddio_to_srcp']=round(reff_parallel(G,idx,'VDDIO',present([d['s'] for d in dp])),2) if 'VDDIO' in idx else 'noVDDIO'
    out['R_vssio_to_srcn']=round(reff_parallel(G,idx,'VSSIO',present([d['s'] for d in dn])),2) if 'VSSIO' in idx else 'noVSSIO'
    out['R_rppdout_to_pad']=round(reff_parallel(G,idx,rppd_out,['PAD']),2) if 'PAD' in idx else 'noPAD'
    out['n_dp']=len(dp); out['n_dn']=len(dn)
    return out

if __name__=='__main__':
    for path,label in [(sys.argv[1],'a'),(sys.argv[2],'b')] if len(sys.argv)>2 else []:
        print(analyze(path,label))
