def compatible(required, offered):
    mismatch=[k for k,v in required.items() if k in offered and str(offered[k]).lower()!=str(v).lower()]
    unknown=[k for k in required if k not in offered]
    return {'mismatch':mismatch,'unknown':unknown,'eligible':not mismatch and not unknown}

def plans(rows, part, buyer, rate, excluded=()):
    candidates=[r for r in rows if r['part']==part and r['company']!=buyer and r['id'] not in excluded]
    result=[]; hidden=[]
    for r in candidates:
        if r['status']!='verified':
            hidden.append(r); continue
        if not compatible({'model':part},r['specs'])['eligible']: continue
        if r['qty']>r['reserve']:
            result.append(dict(kind='direct',source=r['id'],replacement=None,hours=r['hours'],cost=r['price']+r['delivery']+rate*r['hours']))
        elif r['qty']>0 and r['consent'] and r['safe_hours']>0:
            for c in candidates:
                if c['company']!=r['company'] and c['status']=='verified' and c['qty']>c['reserve'] and c['hours']<=r['safe_hours'] and compatible({'model':part},c['specs'])['eligible']:
                    result.append(dict(kind='conditional chain',source=r['id'],replacement=c['id'],hours=r['hours'],cost=r['price']+r['delivery']+c['price']+c['delivery']+rate*r['hours']))
    return {'plans':sorted(result,key=lambda x:x['cost']), 'hidden':hidden}
