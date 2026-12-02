"""Behaviour checks against LuaJIT; no game or userdata emulation claims."""
from pathlib import Path
from lupa.luajit21 import LuaRuntime

lua = LuaRuntime()
lua.execute('''
now = 10000
function time_global() return now end
callbacks = {}
function RegisterScriptCallback(name, fn) callbacks[name] = fn end
function IsStalker(npc) return npc.stalker end
actor = { id = function() return 0 end }
function actor:position() return {} end
other = { live = true, id = function() return 2 end }
function other:alive() return self.live end
npc = { stalker = true, live = true, actor_seen = false, other_seen = true,
        distance = 30, current = other, id = function() return 1 end }
function npc:alive() return self.live end
function npc:see(obj) if obj == actor then return self.actor_seen else return self.other_seen end end
function npc:best_enemy() return self.current end
function npc:position()
    return {distance_to_sqr = function() return npc.distance * npc.distance end}
end
db = {actor = actor}
function blocked()
    local flags = {override = false, result = false}
    on_enemy_eval(npc, actor, flags)
    return flags.override and not flags.result
end
''')
script = Path(__file__).resolve().parents[1] / 'gamedata/scripts/flx_natural_combat_targeting.script'
lua.execute(script.read_text())
lua.execute('''
on_game_start()
assert(callbacks.on_enemy_eval == on_enemy_eval)
assert(blocked(), 'hidden distant actor should not steal attention')
npc.actor_seen = true; assert(not blocked(), 'visible actor eligible'); npc.actor_seen = false
npc.distance = 12; assert(not blocked(), 'near actor eligible'); npc.distance = 30
npc.current = actor; assert(not blocked(), 'existing actor target retained'); npc.current = other
other.live = false; assert(not blocked(), 'dead opponent cannot hold attention'); other.live = true
npc.other_seen = false; assert(not blocked(), 'lost opponent releases attention'); npc.other_seen = true
npc.current = nil; assert(not blocked(), 'no opponent releases attention'); npc.current = other
npc.stalker = false; assert(not blocked(), 'mutants unaffected'); npc.stalker = true
local flags = {override = true, result = true}
on_enemy_eval(npc, actor, flags); assert(flags.result, 'respect previous override')
flags = {override = false, result = false}
on_enemy_eval(npc, other, flags); assert(not flags.override, 'non-actor candidates unchanged')
npc_on_hit_callback(npc, 0, nil, actor); assert(blocked(), 'zero hit ignored')
npc_on_hit_callback(npc, 0.1, nil, actor)
now = 11000; assert(blocked(), 'short reaction delay')
npc_on_hit_callback(npc, 0.1, nil, actor)
now = 11200; assert(not blocked(), 'repeated hit must not extend reaction delay')
now = 20500; assert(not blocked(), 'repeated hit extends retaliation')
now = 21001; assert(blocked(), 'expired retaliation')
npc_on_hit_callback(npc, 0.1, nil, actor)
now = 22500; assert(not blocked())
clear_npc(npc); assert(blocked(), 'cleanup prevents id reuse')
npc.actor_seen = true; npc_on_hit_callback(npc, 0.1, nil, actor)
npc.actor_seen = false; assert(not blocked(), 'visible attacker receives no extra grace when hiding')
reset(); assert(blocked(), 'load resets ephemeral state')
''')
print('PASS: LuaJIT syntax and 20 targeting/lifecycle assertions')
