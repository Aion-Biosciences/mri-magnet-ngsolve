import netgen.occ as occ
for n in ('ThruSections','Solid','Shell','Wire','Face','Glue','OCCGeometry'):
    o=getattr(occ,n,None)
    print(n,repr(o),getattr(o,'__doc__',None))
print('Solid init',occ.Solid.__init__.__doc__)
print('Face init',occ.Face.__init__.__doc__)
print('Sew names',[(n,getattr(getattr(occ,n),'__doc__',None)) for n in dir(occ) if 'Sew' in n or 'Shell' in n])
