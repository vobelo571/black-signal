"""Execute shipped ADB hit-routing and early guards on LuaJIT with mocked actor."""
from pathlib import Path
from lupa.luajit21 import LuaRuntime
s=(Path(__file__).resolve().parents[1]/'gamedata/scripts/grok_actor_damage_balancer.script').read_text(encoding='utf-8-sig')
lua=LuaRuntime()
lua.execute("""
hit=setmetatable({strike=1,fire_wound=2,wound=3,explosion=4,telepatic=5,burn=6}, {__call=function(_,s) return {power=s.power} end})
hitboxes={[1]='head',[12]='torso',[21]='arm',[34]='arm',[7]='leg'}
hitbox_mult={}; no_pen=1
function printf() end
function PBA_a_obh() end
function PBA_a_obd() end
function PBA_a_ohc() end
function get_protection(s,bone) routed=bone; return 0,0,0,0,0,0,0 end
flx_damage_math={explosion_damage=function(p) return p end}
db={actor={health=1,set_health_ex=function(self,hp) self.health=hp end}}
math.random=function() return 1 end
function shot(kind,bone) db.actor.health=1; shit_booster({type=kind,power=0.05},bone); return routed end
""")
a=s.index('function shit_booster('); b=s.index('local trigger =',a)
lua.execute(s[a:b])
a=s.index('function reset_hit_history()'); b=s.index('function actor_on_first_update()',a)
lua.execute(s[a:b])
lua.execute("""
reset_hit_history(); assert(shot(hit.fire_wound,1)==1)
assert(shot(hit.fire_wound,7)==7) -- prior head must not remap leg
reset_hit_history(); shot(hit.fire_wound,1)
assert(shot(hit.fire_wound,1)==12) -- original consecutive-head protection retained
reset_hit_history(); shot(hit.fire_wound,1)
assert(shot(hit.explosion,7)==7) -- unrelated type must not remap limb
reset_hit_history(); shot(hit.strike,1)
assert(shot(hit.fire_wound,1)==1) -- previous non-bullet head is not a headshot chain
reset_hit_history(); shot(hit.fire_wound,1); reset_hit_history()
assert(shot(hit.fire_wound,1)==1) -- load/reset must clear chain
""")
a=s.index('function actor_on_before_hit('); b=s.index('function reset_hit_history()',a)
lua.execute(s[a:b])
lua.execute("""
function time_global() error('guard failed: reached damage handler') end
flx_transition_guard={should_block_hit=function() return transition end}
flx_vortex_collision_guard={should_block_hit=function() return vortex end}
local original=db.actor.health
actor_on_before_hit({type=hit.fire_wound,power=1},7,{ret_value=false})
transition=true; vortex=false
local s={type=hit.fire_wound,power=1}; local f={ret_value=true}
actor_on_before_hit(s,7,f); assert(f.ret_value==false and s.power==0)
transition=false; vortex=true
s={type=hit.strike,power=1}; f={ret_value=true}
actor_on_before_hit(s,7,f); assert(f.ret_value==false and s.power==0)
assert(db.actor.health==original)
""")
print('PASS: actual ADB consecutive-headshot routing, unrelated hits, history reset, cancellation and both early guards')
