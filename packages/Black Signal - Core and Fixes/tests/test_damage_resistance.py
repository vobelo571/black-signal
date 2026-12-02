"""Execute shipped ADB in LuaJIT against deterministic engine-object doubles."""
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime

SCRIPTS = Path(__file__).parents[1] / 'gamedata/scripts'
SETUP = r'''
hit = setmetatable({burn=0,shock=1,chemical_burn=2,radiation=3,telepatic=4,
    wound=5,fire_wound=6,strike=7,explosion=8,wound_2=9,light_burn=10},
    {__call=function(_, h) local t={} for k,v in pairs(h or {}) do t[k]=v end return t end})
values, slots, belt, boosters, weapons = {}, {}, {}, {}, {}
now, game_num = 1000, 3
function time_global() return now end
function printf(...) end
function RegisterScriptCallback(...) end
function SYS_GetParam(_,sec,key,default)
    local v=values[sec] and values[sec][key]
    if v == nil then return default end return v
end
ini_sys={r_float_ex=function(_,s,k) return SYS_GetParam(2,s,k) end}
function ini_file() return {r_string_ex=function() return nil end} end
utils_item={get_upgrades_installed=function() return {} end,
    get_ammo=function() return {'test_ammo'} end}
BoneID={bip01_spine=13,bip01_head=15}
function IsOutfit(o) return o and o.kind=='outfit' end
function IsHeadgear(o) return o and o.kind=='helmet' end
function IsArtefact(o) return o and o.kind=='artefact' end
function item(sec,kind,protections,cond)
    local o={sec=sec,kind=kind,c=cond or 1,protections=protections or {}}
    function o:section() return self.sec end
    function o:condition() return self.c end
    function o:set_condition(c) self.c=c end
    function o:cast_CustomOutfit() return self end
    function o:cast_Helmet() return self end
    function o:GetDefHitTypeProtection(t) return (self.protections[t] or 0)*self.c end
    function o:GetBoneArmor(_) return self.protections[6] or 0 end
    return o
end
local conditions={}
function conditions:BoosterForEach(f) for t,v in pairs(boosters) do f(t,30,v) end end
function conditions:AddWound(...) end
actor={health=1,writes=0}
function actor:item_in_slot(i) return slots[i] end
function actor:iterate_belt(f) for _,v in ipairs(belt) do f(self,v) end end
function actor:cast_Actor() return self end
function actor:conditions() return conditions end
function actor:set_health_ex(v) self.health=v self.writes=self.writes+1 end
function actor:has_info(_) return false end
db={actor=actor}
level={object_by_id=function(id) return weapons[id] end}
perk_based_artefacts={process_artefacts=function(...) end}
zzz_player_injuries_mcm={}
zzz_player_injuries={recieved_damage=function(d,b) bhs_damage=d bhs_bone=b end}
alife_storage_manager={get_state=function() return {diff_game={type=3}} end}
flx_transition_guard={should_block_hit=function() return block_transition or false end}
flx_vortex_collision_guard={should_block_hit=function() return block_vortex or false end}
function close(a,b) assert(math.abs(a-b)<0.000001,tostring(a)..' ~= '..tostring(b)) end
function attack(t,p,b) return {type=t,power=p,draftsman=actor,impulse=0,weapon_id=20,direction={}},b or 13 end
'''

class DamageTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime()
        self.lua.execute(SETUP)
        self.lua.execute('flx_damage_math = {}')
        # Script modules inherit _G through their environment in X-Ray.
        self.lua.execute('setmetatable(flx_damage_math,{__index=_G}); setfenv(assert(loadstring(...)),flx_damage_math)()',
                         (SCRIPTS/'flx_damage_math.script').read_text())
        self.lua.execute((SCRIPTS/'grok_actor_damage_balancer.script').read_text(encoding='utf-8'))

    def test_native_protection_condition_once_and_cap(self):
        self.lua.execute('''
        slots[7]=item('suit','outfit',{[8]=1},0.5)
        slots[12]=item('helmet','helmet',{[8]=0.4},0.5)
        local h=attack(hit.explosion,0.2)
        local p,cap=get_protection(h,13)
        close(p,0.32); close(cap,0.65)
        slots[7].c=1; slots[12].c=1
        p=get_protection(h,13); close(p,0.63)
        slots[7].protections[8]=10
        p=get_protection(h,13); close(p,0.65)
        ''')

    def test_artifact_cap_is_not_actual_resistance(self):
        self.lua.execute('''
        values.arty={hit_absorbation_sect='absorb',explosion_cap=0.2}
        values.absorb={explosion_immunity=0}
        belt={item('arty','artefact')}
        local p,cap=get_protection(attack(hit.explosion,4),13)
        close(p,0); close(cap,0.85)
        slots[7]=item('suit','outfit',{[8]=2})
        p,cap=get_protection(attack(hit.explosion,4),13)
        close(p,0.85); close(cap,0.85)
        ''')

    def test_blast_resolve_keeps_resistance_ratio(self):
        self.lua.execute('''
        for _,power in ipairs({3,3.5,4,12.9}) do
            local naked=flx_damage_math.explosion_damage(power,0,0,1)
            local armored=flx_damage_math.explosion_damage(power,0,0.85,1)
            close(naked,0.75); close(armored/naked,0.15)
        end
        close(flx_damage_math.explosion_damage(0.2,0,0.85,1),0.03)
        close(flx_damage_math.explosion_damage(4,0,0.85,0.5),0.6)
        ''')

    def test_resolve_boundaries(self):
        self.lua.execute('''
        close(flx_damage_math.explosion_damage(0.999,0,0.85,1),0.14985)
        close(flx_damage_math.explosion_damage(1,0,0.85,1),0.1125)
        close(flx_damage_math.explosion_damage(4,0,0.85,0.649),0.6)
        close(flx_damage_math.explosion_damage(4,0,0.85,0.65),0.06)
        close(flx_damage_math.explosion_damage(1,0.2,0.85,1),0.09)
        ''')

    def test_actual_blast_hit_pipeline_hp_and_bhs(self):
        self.lua.execute('''
        local h=attack(hit.explosion,4)
        actor_on_before_hit(h,13,{ret_value=true})
        close(actor.health,0.25); close(bhs_damage,0.75)
        now=2000; actor.health=1
        slots[7]=item('suit','outfit',{[8]=2})
        values.arty={hit_absorbation_sect='absorb',explosion_cap=0.2}
        values.absorb={explosion_immunity=0}; belt={item('arty','artefact')}
        local p=get_protection(attack(hit.explosion,4),13); close(p,0.85)
        h=attack(hit.explosion,4)
        actor_on_before_hit(h,13,{ret_value=true})
        close(actor.health,0.8875); close(bhs_damage,0.1125)
        ''')

    def test_other_resistances_and_bone_selection(self):
        self.lua.execute('''
        for _,t in ipairs({hit.burn,hit.light_burn,hit.shock,hit.chemical_burn,
                hit.telepatic,hit.wound,hit.strike,hit.explosion,hit.fire_wound}) do
            slots={}; belt={}; boosters={}
            local h=attack(t,0.2)
            close(get_protection(h,13,10),0)
            slots[7]=item('suit','outfit',{[t]=0.3})
            local body=get_protection(h,13,10)
            assert(body>0 and body<=0.65)
            local head=get_protection(h,15,10)
            if t==hit.wound or t==hit.fire_wound then close(head,0)
            else close(head,body) end
        end
        ''')

    def test_booster_and_artifact_effects(self):
        self.lua.execute('''
        boosters[13]=0.2
        values.arty={hit_absorbation_sect='absorb'}
        values.absorb={explosion_immunity=0.5}
        belt={item('arty','artefact',{},0.5)}
        close(get_protection(attack(hit.explosion,0.2),13),0.30)
        ''')

    def test_grenade_fragments_use_ballistic_protection(self):
        self.lua.execute('''
        local grenade={}
        function grenade:section() return 'grenade_test' end
        function grenade:id() return 20 end
        function grenade:get_ammo_type() error('grenade is not a firearm') end
        weapons[20]=grenade
        values.grenade_test={hit_type_frag='fire_wound',frags_ap=1}
        slots[7]=item('suit','outfit',{[6]=0.5,[8]=10})
        local h=attack(hit.fire_wound,0.2)
        local flags={ret_value=true}
        actor_on_before_hit(h,13,flags)
        close(actor.health,1-0.2*0.8*0.9*(1-0.4))
        assert(flags.ret_value==false)
        ''')

    def test_cancelled_hits_cannot_touch_hp_bhs_or_armor(self):
        self.lua.execute('''
        slots[7]=item('suit','outfit',{[8]=1})
        for _,mode in ipairs({'flags','transition','vortex'}) do
            block_transition=(mode=='transition'); block_vortex=(mode=='vortex')
            local h=attack(hit.explosion,4)
            actor_on_before_hit(h,13,{ret_value=mode~='flags'})
            close(actor.health,1); close(slots[7].c,1)
            assert(actor.writes==0 and bhs_damage==nil)
        end
        ''')

    def test_only_consecutive_bullet_headshots_redirect(self):
        self.lua.execute('''
        previous_hitbox=15; previous_hit_type=hit.fire_wound
        shit_booster(attack(hit.explosion,0.2),13)
        assert(bhs_bone==13)
        previous_hitbox=15; previous_hit_type=hit.fire_wound
        shit_booster(attack(hit.fire_wound,0.2),3,10)
        assert(bhs_bone==3)
        previous_hitbox=15; previous_hit_type=hit.fire_wound
        shit_booster(attack(hit.fire_wound,0.2),15,10)
        assert(bhs_bone==12 or bhs_bone==21 or bhs_bone==34)
        reset_hit_history(); assert(previous_hitbox==nil and previous_hit_type==nil)
        ''')

    def test_burn_alias_and_zero_condition_tooltip(self):
        self.lua.execute('''
        get_adb_constants('Burn'); assert(hit_type==hit.burn)
        get_adb_constants(hit.light_burn); assert(hit_type==hit.light_burn)
        local o=item('suit','outfit',{[8]=1},0)
        close(get_outfit_value(o,'suit','Explosion',0),0)
        ''')

if __name__=='__main__': unittest.main(verbosity=2)
