"""Generate offline HTML and JSON."""
import argparse
import json
from pathlib import Path
from .experiment import SCENARIO_DIR,load_scenarios,run

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario",action="append")
    parser.add_argument("--data-dir",type=Path,default=SCENARIO_DIR)
    parser.add_argument("--output",type=Path,default=Path("build"))
    parser.add_argument("--list",action="store_true")
    args=parser.parse_args()
    configs=load_scenarios(args.data_dir)
    if args.list:
        for k,v in configs.items():
            print(k,v["title"])
        return
    keys=list(dict.fromkeys(args.scenario or configs))
    if set(keys)-configs.keys():
        parser.error("unknown scenario")
    results=[run(configs[k]) for k in keys]
    args.output.mkdir(parents=True,exist_ok=True)
    for result in results:
        (args.output/(result["id"]+".json")).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    template=(Path(__file__).parent/"viewer.html").read_text(encoding="utf-8")
    marker="__LAB_DATA__"
    if template.count(marker)!=1:
        raise RuntimeError("invalid viewer template")
    payload=json.dumps(results,ensure_ascii=False,allow_nan=False).replace("<","\\u003c")
    path=args.output/"lab.html"
    path.write_text(template.replace(marker,payload),encoding="utf-8")
    print("Open:",path.resolve())

if __name__=="__main__":
    main()
