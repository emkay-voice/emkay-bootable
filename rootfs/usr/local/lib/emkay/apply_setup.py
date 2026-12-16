"""Lay an Emkay setup (a profile, as on emkay.ai/profiles) into this device.

    apply_setup.py SETUP.json      (as emkay, on emkay's virtualenv)

The same file as Emkay in a browser takes (emkay py/emkay_mobile/setup.py,
emkay#325) – one format for a class of tablets and for ten Mark IIs:

    {"id": "school-mads-12", "name": "School – Mads, 12", "lang": "da-DK",
     "age": 12, "learner": "Mads",
     "skills": {"only": [...], "add": [...], "remove": [...]},
     "settings": {...a piece of mycroft.conf...},
     "lock": true, "scripts": {"hello.sh": "..."}}

On a device it is laid in once, at the first start, before OpenVoiceOS
starts: the language and settings into emkay's own mycroft.conf, the skills
it adds installed (pip, OVOS' alpha channel, as the store does), the ones
it leaves out blacklisted, the lock, the learner for the teachers, the
scripts in ~/scripts. "base" (Light or full) and "persist": "never" (a
browser kiosk) are a browser's and are not used here.
"""
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

USER_CONF = Path.home() / ".config/mycroft/mycroft.conf"
SCRIPTS = Path.home() / "scripts"
#: Emkay's own skills: kept whatever skills.only says (as in Emkay's setup.py)
CORE_SKILLS = ("ovos-skill-homescreen", "ovos-skill-fallback-unknown", "ovos-skill-volume",
               "ovos-skill-naptime", "ovos-skill-date-time", "ovos-skill-about-emkay",
               "ovos-skill-guardian", "ovos-skill-store", "ovos-skill-kiosk", "ovos-skill-stop",
               "ovos-skill-ip")


def pkg(skill_id: str) -> str:
    """ovos-skill-yatzy.emkay-voice, ovos-skill-yatzy==0.4.2 and
    github:emkay-voice/ovos-skill-yatzy@main are all ovos-skill-yatzy."""
    s = str(skill_id).strip()
    if s.startswith("github:"):
        s = s.split("/", 1)[-1].split("@")[0]
    return re.split(r"==|>=|<=|~=|!=|<|>", s)[0].split(".")[0].strip().lower()


def pip_spec(p: str) -> str:
    p = str(p).strip()
    if p.startswith("github:"):
        repo, _, ref = p[len("github:"):].partition("@")
        return f"git+https://github.com/{repo}" + (f"@{ref}" if ref else "")
    return p


def merge(into: dict, more: dict) -> dict:
    for k, v in more.items():
        if isinstance(v, dict) and isinstance(into.get(k), dict):
            merge(into[k], v)
        else:
            into[k] = v
    return into


def installed_skills() -> list:
    from ovos_plugin_manager.skills import find_skill_plugins
    return sorted(find_skill_plugins())


def main(path: str) -> int:
    setup = json.loads(Path(path).read_text())
    name = setup.get("name") or setup.get("id") or "a setup"
    print(f"emkay setup: {name}")
    user = json.loads(USER_CONF.read_text()) if USER_CONF.exists() else {}
    if isinstance(setup.get("settings"), dict):
        merge(user, setup["settings"])
    if setup.get("lang"):
        user["lang"] = setup["lang"]
    skills = setup.get("skills") or {}
    for p in skills.get("add") or []:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--pre", "-q", pip_spec(p)])
        print(f"  {p}: {'installed' if r.returncode == 0 else 'not installed'}")
    installed = installed_skills()
    only = {pkg(s) for s in skills.get("only") or []} | {pkg(s) for s in skills.get("add") or []}
    off = set()
    if skills.get("only"):
        off |= {sid for sid in installed if pkg(sid) not in only and pkg(sid) not in CORE_SKILLS}
    off |= {sid for sid in installed if pkg(sid) in {pkg(s) for s in skills.get("remove") or []}}
    if off:
        bl = user.setdefault("skills", {}).setdefault("blacklisted_skills", [])
        bl += sorted(s for s in off if s not in bl)
        print(f"  {len(off)} skill(s) left out")
    if setup.get("lock"):
        # locked with a code nobody knows: the settings stay as the setup made them
        user.setdefault("webui", {}).setdefault("access_token", secrets.token_urlsafe(24))
    user.setdefault("emkay", {})["setup"] = {k: setup.get(k) for k in ("id", "name", "age") if setup.get(k) is not None}
    USER_CONF.parent.mkdir(parents=True, exist_ok=True)
    USER_CONF.write_text(json.dumps(user, indent=2, ensure_ascii=False))
    if isinstance(setup.get("age"), int) and setup.get("learner"):
        try:
            from ovos_teacher_core.grades import grade_for_age
            from ovos_teacher_core.progress import Progress
            prog = Progress()
            ln = prog.switch(str(setup["learner"])) or prog.add(str(setup["learner"]), grade_for_age(setup["age"]))
            prog.set_grade(ln, grade_for_age(setup["age"]))
            prog.save()
            print(f"  learner: {setup['learner']}, {setup['age']}")
        except Exception as e:  # noqa: BLE001
            print(f"  learner not made: {e!r}")
    scripts = setup.get("scripts") or {}
    if isinstance(scripts, dict) and scripts:
        SCRIPTS.mkdir(exist_ok=True)
        for fname, text in scripts.items():
            base = os.path.basename(str(fname))
            if base.endswith(".sh") and not base.startswith("."):
                (SCRIPTS / base).write_text(str(text))
        (SCRIPTS / ".profile.json").write_text(json.dumps({"name": name, "trusted": False, "source": "boot"}))
    print("emkay setup: laid in")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
