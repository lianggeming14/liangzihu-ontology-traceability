"""Prepare a private L4 trade demo, pinned to the reviewed 50-trade workbook."""
import argparse
import csv
import hashlib
import io
import json
import re
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

SOURCE_SHA = '00630cefb9269d6adb5d5cd8efd0efce33d6aca50a18e7d1f9a2e21d1bf891f1'

FIELDS = {'可信度':'source_credibility', '备注':'source_note', '扣水率':'water_deduction_percent',
          '谁的秤':'scale_owner_source', '差额处理':'scale_difference_handling'}
KEYS = {'ponds':('pond_id',), 'cohorts':('cohort_id',), 'stocking_events':('event_id',),
        'harvests':('harvest_id',), 'harvest_sale_allocations':('allocation_id',), 'sales':('sale_id',),
        'sale_items':('sale_id','grade','quality_grade'), 'settlements':('settlement_id',),
        'settlement_deductions':('deduction_id',), 'cost_entries':('cost_id',), 'purchases':('purchase_id',),
        'partners':('partner_id',), 'price_observations':('observed_at','channel','market_id','region')}
REFS = {'cohorts':{'pond_id':'ponds'}, 'stocking_events':{'pond_id':'ponds','cohort_id':'cohorts','supplier_id':'partners'},
        'harvests':{'pond_id':'ponds','cohort_id':'cohorts'}, 'harvest_sale_allocations':{'harvest_id':'harvests','sale_id':'sales'},
        'sales':{'pond_id':'ponds','cohort_id':'cohorts','customer_id':'partners'}, 'sale_items':{'sale_id':'sales'},
        'settlements':{'sale_id':'sales'},'settlement_deductions':{'settlement_id':'settlements'},
        'cost_entries':{'pond_id':'ponds','cohort_id':'cohorts','purchase_id':'purchases'},'purchases':{'supplier_id':'partners'}}
EXPECTED = {'ponds':6,'cohorts':10,'stocking_events':10,'harvests':50,'harvest_sale_allocations':50,'sales':50,
            'sale_items':55,'settlements':50,'settlement_deductions':58,'cost_entries':90,'purchases':50,'partners':14,'price_observations':100}


def cell(value):
    return '' if value is None else str(value)


def field_name(field, rows):
    if field in FIELDS:
        return FIELDS[field]
    if field.endswith('_at') and any(len(cell(row[field])) > 10 for _, row in rows):
        return field[:-3] + '_local_time'
    return field


def spec(field):
    if field == 'is_synthetic':
        return {'type':'boolean'}
    if field in ('count','initial_count','workbook_row','payment_terms_days'):
        return {'type':'integer'}
    if field.endswith('_cny'):
        return {'type':'number','unit':'CNY'}
    if field.endswith('_kg') and field not in ('price_yuan_per_kg','unit_price_cny_per_kg'):
        return {'type':'number','unit':'kg'}
    if field in ('price_yuan_per_kg','unit_price_cny_per_kg'):
        return {'type':'number','unit':'CNY/kg'}
    if field in ('quantity','area_mu','mean_depth_m','water_deduction_percent','mean_weight_g','initial_mean_weight_g'):
        units={'area_mu':'mu','mean_depth_m':'m','water_deduction_percent':'percent','mean_weight_g':'g','initial_mean_weight_g':'g'}
        return {'type':'number','unit':units.get(field)}
    if field in ('start_date','end_date','period_start','period_end','final_received_on','occurred_at'):
        return {'type':'string','format':'date'}
    return {'type':'string'}


def encode_csv(rows):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8')


def amount(value):
    return Decimal(str(value)).quantize(Decimal('.01'))


def prepare(workbook_path):
    if hashlib.sha256(workbook_path.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError('Workbook does not match the reviewed 50-trade source digest')
    workbook = load_workbook(workbook_path, read_only=True, data_only=True, keep_links=False)
    raw = {}
    for sheet in workbook:
        values = iter(sheet.values)
        header = next(values)
        assert len(header) == len(set(header)) and all(isinstance(key,str) for key in header)
        raw[sheet.title] = [(n,dict(zip(header,row))) for n,row in enumerate(values,2) if any(v is not None for v in row)]
    workbook.close()

    def sheet_name(table):
        return 'stockings' if table == 'stocking_events' else table

    sources = {table:raw[sheet_name(table)] for table in KEYS}
    assert {t:len(rows) for t,rows in sources.items()} == EXPECTED
    identifiers = {}
    for table,rows in sources.items():
        index={}
        for _,row in rows:
            key = tuple(cell(row[x]) for x in KEYS[table])
            suffix = key[0].lower() if len(key)==1 else hashlib.sha256(json.dumps(key,ensure_ascii=False).encode()).hexdigest()[:20]
            assert key not in index and re.fullmatch(r'[a-z0-9]+',suffix)
            index[key] = f'l4t50_{table}_{suffix}'
        assert len(set(index.values())) == len(index)
        identifiers[table]=index

    buyer_freight = {item['settlement_id'] for _,item in sources['settlement_deductions'] if item['deduction_type']=='运费' and item['payer']=='买方'}
    assert len(buyer_freight)==17
    items = defaultdict(Decimal)
    for _,r in sources['sale_items']:
        items[r['sale_id']] += amount(r['amount_cny'])
    cent_difference = {r['sale_id'] for _,r in sources['sales'] if amount(r['gross_revenue_cny'])!=items[r['sale_id']]}
    assert cent_difference == {'S006'}

    tables = {}
    refs = 0
    remap = []
    for table,rows in sources.items():
        tables[table] = []
        for sheet_row,source in rows:
            key = tuple(cell(source[f]) for f in KEYS[table])
            new_id = identifiers[table][key]
            row = {'id':new_id,'source_id':key[0] if len(key)==1 else json.dumps(key,ensure_ascii=False),
                   'workbook_sheet':sheet_name(table),'workbook_row':sheet_row,'workbook_sha256':SOURCE_SHA,
                   'is_synthetic':'true'}
            for field,value in source.items():
                mapped_name=field_name(field,rows)
                if field in REFS.get(table,{}):
                    row['source_'+mapped_name]=cell(value)
                    row[mapped_name]=identifiers[REFS[table][field]][(cell(value),)] if value is not None else ''
                    refs+=value is not None
                else:
                    row[mapped_name]=cell(value)
            if table == 'settlements':
                row['settlement_review']='buyer_freight_in_recorded_deduction' if source['settlement_id'] in buyer_freight else ''
            if table == 'sales':
                row['reconciliation_status']='one_cent_source_difference' if source['sale_id'] in cent_difference else ''
            if table in ('ponds','partners'):
                row['legacy_identity_status']='unverified_distinct_in_trial'
            tables[table].append(row)
            remap.append({'table':table,'source_id':row['source_id'],'local_id':new_id,'sheet':sheet_name(table),'row':sheet_row})
    assert refs==833

    mapping = {'version':'lzo-l4-trade-50-verified-source/1', 'schema_version':'1', 'encoding':'utf-8',
        'dataset_label':'L4 武昌鱼 50 笔模拟交易（隔离试录）',
        'definitions':{'tables':{table:{'columns':{k:spec(k) for k in rows[0]}} for table,rows in tables.items()}},
        'table_domains':{'stocking_events':'ProductionEvent','harvests':'ProductionEvent'},
        'relations':[{'source_table':table,'field':field,'target_table':dest,'target_field':'id','kind':'scalar',
                      'evidence':'Explicit source workbook foreign key resolved inside this trial package.'}
                     for table,cols in REFS.items() for field,dest in cols.items()]}

    settlement_by_sale={r['sale_id']:r for _,r in sources['settlements']}
    deductions_by_st=defaultdict(lambda:defaultdict(Decimal))
    for _,r in sources['settlement_deductions']:
        deductions_by_st[r['settlement_id']][r['deduction_type']]+=amount(r['amount_cny'])
    costs=defaultdict(Decimal)
    for _,r in sources['cost_entries']:
        costs[r['cohort_id']]+=amount(r['amount_cny'])
    summary=defaultdict(lambda:{'gross':Decimal(0),'deductions':Decimal(0),'net':Decimal(0),'trade_count':0})
    view=[]
    fixes=0
    for sheet_row,r in raw['50笔交易明细']:
        sale=r['交易编号']
        st=settlement_by_sale[sale]
        deductions=deductions_by_st[st['settlement_id']]
        total=amount(st['deductions_amount_cny'])
        assert total==sum(deductions.values())
        fixes+=total!=amount(r['扣款合计元'])
        totals=summary[r['养殖批次']]
        totals['gross']+=amount(st['gross_sales_amount_cny'])
        totals['deductions']+=total
        totals['net']+=amount(st['net_amount_cny'])
        totals['trade_count']+=1
        transaction = {key: value for key, value in r.items() if key not in ('本批总成本元','本批总收入元','本批利润元')}
        notes=[]
        if st['settlement_id'] in buyer_freight:
            notes.append('买方运费计入原结算扣款')
        if sale in cent_difference:
            notes.append('销售和明细差0.01元')
        transaction.update({'交易编号':identifiers['sales'][(sale,)],'原交易编号':sale,
                            '塘口':identifiers['ponds'][(r['塘口'],)],'原塘口编号':r['塘口'],
                            '养殖批次':identifiers['cohorts'][(r['养殖批次'],)],'原养殖批次编号':r['养殖批次'],
                            '成交金额元':amount(st['gross_sales_amount_cny']),
                            '佣金元':deductions.get('佣金',Decimal('0.00')), '运费元':deductions.get('运费',Decimal('0.00')),
                            '其他扣款元':total-deductions.get('佣金',0)-deductions.get('运费',0),'扣款合计元':total,
                            '净额元':amount(st['net_amount_cny']),'实收元':amount(st['received_amount_cny']),
                            '原工作表行号':sheet_row,'待核对':'；'.join(notes)})
        view.append(transaction)
    cohort_view=[{'养殖批次本地ID':identifiers['cohorts'][(cohort,)],'原批次编号':cohort,'交易笔数':vals['trade_count'],
                  '毛销售额元':vals['gross'],'结算扣款元':vals['deductions'],'结算净额元':vals['net'],
                  '成本元':costs[cohort],'按源结算净额减成本元':vals['net']-costs[cohort]}
                 for cohort,vals in sorted(summary.items())]
    prepared = {'source_sha256':SOURCE_SHA,'workbook_sheets':len(raw),'input_tables':EXPECTED,'input_rows':len(remap),
        'internal_relations':refs,'source_wide_deduction_fixes':fixes,'buyer_freight_review':len(buyer_freight),
        'source_cent_difference_rows':len(cent_difference),'identity_policy':'new local trial IDs with original keys retained',
        'recorded_net_less_cost_cny':str(sum(row['按源结算净额减成本元'] for row in cohort_view))}
    return tables, mapping, remap, view, cohort_view, prepared


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workbook', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New private output directory')
    args = parser.parse_args()
    tables, mapping, remap, view, cohorts, summary = prepare(args.workbook)
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    partial=output/'input.building.zip'
    with zipfile.ZipFile(partial,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        for table,rows in sorted(tables.items()):
            archive.writestr(zipfile.ZipInfo(table+'.csv',date_time=(2026,12,9,0,0,0)),encode_csv(rows),compress_type=zipfile.ZIP_DEFLATED)
    (output/'mapping.json').write_text(json.dumps(mapping,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for name,rows in [('id-crosswalk.csv',remap),('trade-review.csv',view),('cohort-review.csv',cohorts)]:
        (output/name).write_bytes(b'\xef\xbb\xbf'+encode_csv(rows))
    (output/'preparation.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    partial.replace(output/'l4-trade-50.zip')
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':
    main()
