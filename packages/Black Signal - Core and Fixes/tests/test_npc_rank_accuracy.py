"""Audit the active AlifeTactics rank hook; no second rank scaling is installed."""
from pathlib import Path
import re
from lupa.luajit21 import LuaRuntime

MODS = Path(__file__).resolve().parents[2]
PROFILE = MODS.parent / "profiles/G.A.M.M.A/modlist.txt"
ACTIVE = [line[1:] for line in PROFILE.read_text(encoding="utf-8-sig").splitlines() if line.startswith("+")]

def winner(rel):
    candidates = [MODS.parent / "overwrite/gamedata" / rel]
    candidates += [MODS / name / "gamedata" / rel for name in ACTIVE]
    return next(path for path in candidates if path.is_file())

source = winner("scripts/at_accuracy.script").read_text(encoding="utf-8-sig")
settings = winner("configs/axr_options.ltx").read_text(encoding="utf-8-sig")
keys = {}
for line in settings.splitlines():
    match = re.match(r"\s*at/effectiveness/accuracy/(\w+)\s*=\s*(\S+)", line)
    if match:
        key, value = match.groups()
        keys[key] = value == "true" if value in ("true", "false") else float(value)
assert keys["disp_enabled"] and keys["move_enabled"]
tiers = ["novice", "trainee", "experienced", "professional", "veteran", "expert", "master", "legend"]
cones = [keys["acc_disp_" + tier] for tier in tiers]
assert all(a > b > 0 for a, b in zip(cones, cones[1:])), cones

lua = LuaRuntime()
g = lua.globals()
g.values = lua.table_from(keys)
g.tiers = lua.table_from(tiers)
lua.execute("""
callbacks = {}
function RegisterScriptCallback(name, fn) callbacks[name] = fn end
at_mcm = {cfg=values, get_config=function(key) return values[key] end}
xcreature = {RANK_TIERS=tiers}
ranks = {get_obj_rank_name=function(obj) return obj.tier end}
at_faction = {has_flavor=function(obj) return obj.flavor ~= false end}
at_debug = {update_config=function() end, info=function() end, is_on=function() return false end}
local timer={start=function(self) return self end, stop=function() end}
xprofiler={new_if=function() return timer end}
at_effects_resolver={EFFECT={SHOT_DISPERSION='shot'}, register=function(_,fn) provider=fn end}
""")
lua.execute(source)
lua.execute("""
on_game_start()
callbacks.actor_on_first_update()
for _, tier in ipairs(tiers) do
    local npc={tier=tier}
    assert(provider(npc)==values['acc_disp_'..tier])
    for _, movement in ipairs({0,1}) do
        local shot={dispersion=2}
        callbacks.npc_shot_dispersion(npc,nil,1,movement,shot)
        assert(math.abs(shot.dispersion-2*values['acc_move_'..tier])<1e-10)
    end
    local standing={dispersion=2}
    callbacks.npc_shot_dispersion(npc,nil,1,2,standing)
    assert(standing.dispersion==2)
end
assert(provider({tier='novice',flavor=false})==nil)
values.disp_enabled=false
assert(provider({tier='legend'})==nil)
values.disp_enabled=true
values.move_enabled=false
local shot={dispersion=2}; callbacks.npc_shot_dispersion({tier='legend'},nil,1,1,shot)
assert(shot.dispersion==2)
""")
print("PASS: effective rank curve and actual LuaJIT hook across eight ranks; walk/run/stand and toggles")
print("Source:", winner("scripts/at_accuracy.script"))
print("Settings:", winner("configs/axr_options.ltx"))
