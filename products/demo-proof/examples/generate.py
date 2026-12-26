"""Generate schema examples from the original, synthesized sample media."""
import json
from pathlib import Path
HERE=Path(__file__).parent
OLD="a"*40
NEW="b"*40
def ev(key,kind,file,caption,commit):
    return dict(id=key,kind=kind,file=file,caption=caption,declared_commit=commit,sha256="")
def check(key,title,result,refs,expected,observed,method="manual"):
    return dict(id=key,title=title,method=method,declared_result=result,evidence_ids=refs,expected=expected,observed=observed)
game=dict(schema_version=1,project_id="orbital-run",name="轨道救援 / Orbital Rescue",target_commit=NEW,environment="原创模拟证据 / Synthetic evidence; no Unity run",
 evidence=[ev("screen","image","game.png","计分面板 / Scoreboard",NEW),ev("clip","video","game.webm","模拟录像 / Synthetic clip",NEW),ev("timing","log","game.txt","计时样例 / Timing sample",NEW)],
 checks=[check("score","得分反馈 / Score feedback","pass",["screen","clip"],"计分条更新 / Score updates","示例中更新 / Updated in fixture"),check("time","计时记录 / Timing log","pass",["timing"],"包含计时 / Timing present","含两条记录 / Two events"),check("mobile","手机操作 / Mobile controls","unverified",[],"触控可用 / Touch input works","未操作 / Not exercised")])
before=dict(schema_version=1,project_id="lamp-web",name="桌灯预约 / Desk Lamp Booking",target_commit=OLD,environment="原创 Web 报告夹具 / Synthetic web report fixture",
 evidence=[ev("screen","image","web-old.png","旧界面 / Old UI",OLD),ev("log","log","web-old.txt","回归记录 / Regression log",OLD)],
 checks=[check("submit","提交反馈 / Submit feedback","fail",["screen","log"],"可见提示 / Visible banner","缺失 / Missing","automated"),check("layout","桌面布局 / Desktop layout","pass",["screen"],"正常显示 / Readable","正常 / Readable"),check("legacy","旧按钮 / Old button","unverified",[],"保留 / Present","未测 / Not exercised")])
after=dict(before,target_commit=NEW,
 evidence=[ev("screen","image","web-new.png","新版界面 / New UI",NEW),ev("log","log","web-new.txt","回归记录 / Regression log",NEW)],
 checks=[check("submit","提交反馈 / Submit feedback","pass",["screen","log"],"可见提示 / Visible banner","已出现 / Visible","automated"),before["checks"][1],check("keys","键盘操作 / Keyboard navigation","unverified",[],"键盘可操作 / Operable by keyboard","未测 / Not exercised")])
for name,data in [("game",game),("web-before",before),("web-after",after)]:
    (HERE/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
