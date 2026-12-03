import pathlib, openpyxl, collections, json
for p in sorted(pathlib.Path("/tmp").glob("alio-growth-*.xlsx")):
    print("WORKBOOK",p.name)
    w=openpyxl.load_workbook(p,read_only=True,data_only=True)
    for s in w:
        if s.max_column==1:s.reset_dimensions()
        it=s.iter_rows(max_col=25,values_only=True)
        print("SHEET",s.title)
        for i in range(5):
            row=next(it,None)
            if row is None:break
            print("ROW",i+1,json.dumps(row,ensure_ascii=False,default=str))
        wrows=collections.Counter()
        for row in it:
            for v in row[:9]:
                if isinstance(v,str) and v.strip():wrows[v.strip()]+=1
        print("COMMON LABELS",json.dumps(wrows.most_common(45),ensure_ascii=False))
    w.close()
