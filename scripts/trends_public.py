"""Compact, lossless (relative to retained metrics) static-site candidate export.

Only aggregates and NDL source metadata leave the temporary research workspace.
Arrays use documented field order; an ID is local to a snapshot, never a
historical person identifier. All normalized rates use the saved denominators.
"""
from pathlib import Path
import gzip

from trends_core import compact, write_atomic
from trends_experiment import monthly_rising
from trends_stopwords import rankable, RANKING_STOP
from collections import Counter

WORD_SHARD = 128
PROFILE_SHARD = 32
INDEX_FIELDS = ["word","count","speech_count","meeting_count","member_count",
                "caucus_count","meeting_type_count","member_mentions"]
ENTITY_FIELDS = {
    "members":["name","reading","tokens"],
    "caucuses":["caucus","tokens"],
    "committees":["house","meeting","tokens"],
}
DETAIL_FIELDS = ["monthly_counts","top_members","top_caucuses","top_meetings","sources"]


def canonical_source(sid):
    issue,order=sid.rsplit("_",1)
    return "https://kokkai.ndl.go.jp/txt/"+issue+"/"+str(int(order))


def export_public(result, report, root):
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Public export directory must be empty")
    sizes={}
    def emit(path,obj):
        data=compact(obj)+b"\n"
        write_atomic(root/path,data)
        sizes[path]=(len(data),len(gzip.compress(data,compresslevel=6,mtime=0)))

    words=result["words"]
    ordered=sorted(words)
    word_ids={w:i for i,w in enumerate(ordered)}
    month_tokens=result["month_tokens"]
    months=sorted(month_tokens)
    if sum(month_tokens.values())!=result["tokens"]:
        raise ValueError("Monthly denominator mismatch")
    keys={"members":("name","reading"),"caucuses":("caucus",),"committees":("house","meeting")}
    profiles={kind:sorted(result[kind],key=lambda r:tuple(r[k] for k in keys[kind])) for kind in keys}
    expected_counts={"members":result["member_identities"],"caucuses":result["caucus_labels"],
                     "committees":result["meeting_types"]}
    expected_tokens={"members":result["member_tokens"],"caucuses":result["caucus_tokens"],"committees":result["tokens"]}
    for kind,rows in profiles.items():
        if len(rows)!=expected_counts[kind] or sum(r["tokens"] for r in rows)!=expected_tokens[kind]:
            raise ValueError("Profile coverage mismatch: "+kind)
    entity_ids={kind:{tuple(row[k] for k in keys[kind]):i for i,row in enumerate(profiles[kind])} for kind in keys}
    emit("entities.json",{kind:[[r[k] for k in ENTITY_FIELDS[kind]] for r in profiles[kind]] for kind in keys})
    emit("words/index.json",[[words[w][k] for k in INDEX_FIELDS] for w in ordered])
    if "person_name_candidates" in result:
        people=result["person_name_candidates"]
        emit("words/person-names.json",{"fields":["word_id","person_candidate_occurrences"],
             "meaning":"辞書の人名判定形態素または連続する姓・名の出現回数。人物同定ではなく、組織・地名と重なる場合あり。",
             "rows":[[word_ids[w],n] for w,n in sorted(people.items(),key=lambda x:(-x[1],x[0]))]})


    def top_rows(rows, kind):
        return [[entity_ids[kind][tuple(r[k] for k in keys[kind])],r["count"]] for r in rows]

    month_counts={month:Counter() for month in months}
    for start in range(0,len(ordered),WORD_SHARD):
        details=[];source_catalog=[];source_ids={}
        for w in ordered[start:start+WORD_SHARD]:
            row=words[w]
            monthly={r["month"]:r["count"] for r in row["monthly"]}
            if set(monthly)!=set(months) or sum(monthly.values())!=row["count"]:
                raise ValueError("Word monthly total mismatch: "+w)
            series=[monthly[m] for m in months]
            for m,n in zip(months,series):
                if n and rankable(w):month_counts[m][w]=n
            refs=[]
            for source in row["sources"]:
                sid=source["speechID"]
                if source["issueID"]!=sid.rsplit("_",1)[0]:
                    raise ValueError("Source identifier mismatch")
                url=source["url"]
                item=(sid,source["date"],source["speaker"],None if url==canonical_source(sid) else url)
                if item not in source_ids:
                    source_ids[item]=len(source_catalog)
                    source_catalog.append(list(item))
                refs.append([source_ids[item],source["count"]])
            details.append([series,top_rows(row["top_members"],"members"),
                            top_rows(row["top_caucuses"],"caucuses"),
                            top_rows(row["top_meetings"],"committees"),refs])
        emit("words/%04d.json"%(start//WORD_SHARD),{"rows":details,"sources":source_catalog})

    for kind,rows in profiles.items():
        for start in range(0,len(rows),PROFILE_SHARD):
            chunk=[]
            for row in rows[start:start+PROFILE_SHARD]:
                terms=[[word_ids[t["word"]],t["count"]] for t in row["terms"]]
                if kind=="members":
                    # Preserve the published relative index; rates can be derived.
                    distinctive=[[word_ids[t["word"]],t["count"],t["relative_index"]] for t in row["distinctive"]]
                    chunk.append([terms,distinctive])
                else:chunk.append([terms])
            emit("%s/%04d.json"%(kind,start//PROFILE_SHARD),chunk)

    def overview(rows,limit=50):
        return [[word_ids[r["word"]],r["word"],r["count"],r["member_count"],r["caucus_count"],r["meeting_count"]]
                for r in rows[:limit]]
    monthly=[]
    for i,month in enumerate(months):
        prior=Counter()
        prior_tokens=0
        for previous in months[max(0,i-3):i]:
            prior.update(month_counts[previous]);prior_tokens+=month_tokens[previous]
        rising,emerging=monthly_rising(month_counts[month],month_tokens[month],prior,prior_tokens)
        info={"month":month,"comparison_tokens":prior_tokens,
              "low_volume":month_tokens[month]<30000 or prior_tokens<30000}
        monthly.append({**info,"rising_count":len(rising),"emerging_count":len(emerging)})
        emit("trends/"+month+".json",{**info,
             "rising":[{"id":word_ids[r["word"]],**r} for r in rising],
             "emerging":[{"id":word_ids[r["word"]],**r} for r in emerging]})
    index={
        "schema":1,"analysis_revision":report.get("normalization",{}).get("version",1),"period":report["period"],"method":report["method"],
        "tokens":result["tokens"],"meetings":report["meetings"],"speech_records":report["speech_records"],
        "member_identities":result["member_identities"],"caucus_labels":result["caucus_labels"],
        "meeting_types":result["meeting_types"],"word_count":len(words),
        "word_shard":WORD_SHARD,"profile_shard":PROFILE_SHARD,
        "ranking_excluded_labels":sorted(RANKING_STOP),
        "months":months,"month_tokens":[month_tokens[m] for m in months],
        "word_index_fields":INDEX_FIELDS,"entity_fields":ENTITY_FIELDS,"word_detail_fields":DETAIL_FIELDS,
        "source_fields":["speechID","date","speaker","url_override"],
        "overview_fields":["id","word","count","member_count","caucus_count","meeting_count"],
        "profile_fields":{"members":["terms","distinctive"],"caucuses":["terms"],"committees":["terms"]},
        "top_frequent":overview(report["most_frequent"]),
        "top_widespread_members":overview(report["most_widespread_members"]),
        "top_widespread_meetings":overview(report["most_widespread_meetings"]),
        "top_phrases":overview(report["phrase_candidates"]),
        "monthly_trends":monthly,
        "entity_count":{kind:len(rows) for kind,rows in profiles.items()},
    }
    if "person_name_candidates" in result:
        index["person_name_candidates"]={"path":"words/person-names.json","count":len(result["person_name_candidates"]),"method":"POS-based tokens or adjacent surname+given name; not disambiguated identities"}
    if "source_snapshot" in report:index["source_snapshot"]=report["source_snapshot"]
    emit("index.json",index)
    biggest=max(sizes,key=lambda k:sizes[k][0])
    detail_sizes=[v for k,v in sizes.items() if k not in {"index.json","entities.json","words/index.json"}]
    return {"files":len(sizes),"bytes":sum(v[0] for v in sizes.values()),
            "gzip_bytes":sum(v[1] for v in sizes.values()),
            "index_bytes":sizes["index.json"][0],"index_gzip_bytes":sizes["index.json"][1],
            "word_index_bytes":sizes["words/index.json"][0],"word_index_gzip_bytes":sizes["words/index.json"][1],
            "entities_bytes":sizes["entities.json"][0],
            "max_file":biggest,"max_file_bytes":sizes[biggest][0],
            "max_detail_bytes":max((v[0] for v in detail_sizes),default=0),
            "max_detail_gzip_bytes":max((v[1] for v in detail_sizes),default=0)}


