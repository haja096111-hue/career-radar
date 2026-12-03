"""Strict ALIO export mappings based on the five observed official workbooks.
Mixed-unit policy rows are accepted only when the row explicitly identifies a monetary amount.
"""
import re
import openpyxl
from scripts.database import digest
from scripts.growth import row,num,unique
URL="https://alio.go.kr/statistics/employeeAvg.do"
STAFF={"정규직-일반정규직-현원-계":"regular_staff","정규직-무기계약직-현원-계":"contract_staff"}
INCOME={"수입 > 수입합계":"public_funding_receipts","지출 > 지출합계":"public_funding_outlays","정부순지원수입 > 합계":"government_net_support"}
WELFARE={"총계(A+B)":"welfare_total","소계(A)":"welfare_payroll","소계(B)":"welfare_nonpayroll"}
for cat,m in {"보육비":"childcare","학자금":"education","의료비 및 건강검진비":"health","주택자금":"housing","선택적복지제도":"selective","문화여가비":"culture"}.items():
    for prefix in ("급여성","비급여성"):WELFARE[prefix+" > "+cat]="welfare_"+m
BALANCE={
    "육아휴직사용자수":{"전체 사용자 수":"parental_leave_users"},
    "출산휴가사용자수":{"출산휴가 사용자 수":"maternity_leave_users"},
    "임신기육아기단축근무제사용자수":{"임신기 단축 근무제":"pregnancy_reduced_hours_users","육아기 단축 근무제":"childcare_reduced_hours_users"},
    "유연근무현황":{"탄력근무제-전체-계-인원수":"flexible_hours_users","원격근무제-전체-계-인원수":"remote_work_users"},
    "가족돌봄휴가사용자수":{"전체":"family_care_leave_users"},
    "가족돌봄휴직사용자수":{"전체":"family_care_break_users"}
}
def workbook_rows(kind,path,now):
    w=openpyxl.load_workbook(path,read_only=True,data_only=True)
    out=[]
    try:
        for s in w:
            name=re.sub(r"\s+","",s.title)
            if kind=="staff" and not name.endswith("임직원수"):continue
            if kind=="income" and name not in ("수입지출현황(고유사업)","정부순지원수입(고유사업)"):continue
            if kind=="welfare" and not ("예산상복리후생비" in name or "사내복지기금조성현황" in name):continue
            balance_map=next((m for k,m in BALANCE.items() if name.endswith(k)),None)
            if kind=="balance" and not balance_map:continue
            if kind=="policy" and not (name.endswith("휴직급여지급현황") or name.endswith("퇴직금가산지급현황")):continue
            if s.max_column==1:s.reset_dimensions()
            it=s.iter_rows(max_col=25,values_only=True)
            units=" ".join(str(x) for x in next(it))
            h={str(x).strip():i for i,x in enumerate(next(it)) if x is not None}
            if not {"기관명","주무부처","상위기관"}<=h.keys():raise ValueError("ALIO headers")
            multiplier=1000000 if kind=="income" else 1000 if kind in ("welfare","policy") else 1
            if {1000000:"백만원",1000:"천원",1:"명"}[multiplier] not in units:raise ValueError("ALIO unit")
            years=[]
            for k,i in h.items():
                m=re.fullmatch(r"(20\d\d)년(?: (남|여))?",k)
                if m:years.append((int(m[1]),m[2],i))
            if not years:raise ValueError("ALIO years")
            for vals in it:
                get=lambda k:str(vals[h[k]] or "").strip() if k in h else ""
                company=get("기관명");parent=get("상위기관")
                if not company:continue
                key=digest("alio-institution",company+"|"+parent)
                label=get("항목") or get("구분")
                scope=""
                if kind=="staff":
                    metric=STAFF.get(label);scope="ALIO 임직원 현원"
                elif kind=="income":
                    metric=INCOME.get(label);scope="ALIO 고유사업 수입지출 (회계 매출과 구분)"
                elif kind=="welfare":
                    if "예산상복리후생비" in name:
                        metric=WELFARE.get(label);scope=get("구분")+" / 예산 편성 복리후생 지급"
                        if " > " in label:scope+=" / "+label.split(" > ")[0]
                        if get("구분")!="정규직(일반정규직)":continue
                    else:
                        metric="welfare_fund_balance" if label=="당해연도말 기금잔액(E)" else None
                        scope="사내복지기금 총액"
                elif kind=="policy":
                    metric=("leave_policy_payment" if name.endswith("휴직급여지급현황") else "retirement_policy_payment") if label=="기관 고유지급금액" else None
                    scope=get("구분")+" / 기관 고유지급금액 (기관 공시 총액)"
                else:
                    metric=balance_map.get(label);scope="ALIO 제도 이용 인원"
                if not metric:continue
                for year,sex,i in years:
                    n=num(vals[i])
                    if n is None or n<0:continue
                    # Latest year is not confirmed annual actual; never calculate from it.
                    basis="actual" if year<now.year else "unspecified"
                    sc=scope+(" / "+sex if sex else "")
                    out.append(row("alio_"+kind,key,company,year,metric,round(n*multiplier,4),sc,basis,URL,now.isoformat(),s.title+" / "+label+(" / "+parent if parent else "")))
    finally:w.close()
    if kind=="policy":
        # Mixed-unit workbooks can repeat the same employment category and item
        # for an institution/year without a differentiating column. Never sum,
        # select the first/last value, or publish a conflicting amount.
        groups={}
        conflicts=set()
        for r in out:
            key=r["id"]
            if key in groups and groups[key]["value"]!=r["value"]:
                conflicts.add(key)
            else:
                groups[key]=r
        out=[r for key,r in groups.items() if key not in conflicts]
        print("ALIO POLICY QUALITY:", "accepted",len(out),"conflicting identities excluded",len(conflicts))
        if not {"leave_policy_payment","retirement_policy_payment"}<={r["metric"] for r in out}:
            raise ValueError("missing policy metric")
    if len(out)<100:raise ValueError("incomplete ALIO export")
    return unique(out)
