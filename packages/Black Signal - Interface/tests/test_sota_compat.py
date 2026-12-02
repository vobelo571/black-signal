from pathlib import Path
import sys, unittest
from lupa.luajit21 import LuaRuntime
sys.path.insert(0,r'D:/GAMMA/mods/Black Signal - Core and Fixes/tests')
from test_damage_resistance import SETUP
ROOT=Path(__file__).resolve().parents[1]/'gamedata/scripts'
ADB=Path(r'D:/GAMMA/mods/Black Signal - Core and Fixes/gamedata/scripts')
class Tests(unittest.TestCase):
 def setUp(self):
  self.l=LuaRuntime(); self.l.execute(SETUP)
  self.l.execute("ini_sys.r_float_ex=function(_,s,k) assert(type(k)=='string','r_float_ex requires a key'); return SYS_GetParam(2,s,k) end")
  self.l.execute("grok_actor_damage_balancer={}; setmetatable(grok_actor_damage_balancer,{__index=_G}); setfenv(assert(loadstring(...)),grok_actor_damage_balancer)()",(ADB/'grok_actor_damage_balancer.script').read_text())
  self.l.execute("game={translate_string=function(s) return s end}; ui_inventory={stat_radia={magn=1}}; grok_remove_belt_duplicates={}; before={}; for k,v in pairs(grok_actor_damage_balancer) do before[k]=v end; sota_stats_tweak_gamma={}; setmetatable(sota_stats_tweak_gamma,{__index=_G})")
  self.l.execute('setmetatable(grok_remove_belt_duplicates,{__index=_G}); setfenv(assert(loadstring(...)),grok_remove_belt_duplicates)()', (ROOT/'grok_remove_belt_duplicates.script').read_text())
  self.l.execute("ui_inventory.UIInventory={}; ui_inventory.color_settings={idp_stats_inv=0}; ui_inventory.stats_round_idp=function(v) return v end; ui_inventory.st_perc='%'")
  full=(ROOT/'sota_stats_tweak_gamma.script').read_text()
  source=full.split('local og_override_stats_table')[0]
  source+='\n'+full[full.index('function ui_inventory.UIInventory:UpdateStats()'):full.index('function ui_inventory.UIInventory:UpdateStatsBonus()')]
  self.l.execute('setfenv(assert(loadstring(...)),sota_stats_tweak_gamma)()',source)
 def test_no_gameplay_mutation(self):
  self.l.execute("for k,v in pairs(before) do assert(grok_actor_damage_balancer[k]==v,k) end; assert(grok_actor_damage_balancer.protection_to_hit_type.Radiation==nil)")
 def test_radiation_with_belt_has_no_cap_key_or_stale_combat_cap(self):
  self.l.execute("""
  ini_sys.r_float_ex=function(_,s,k)
   assert(type(k)=='string', 'r_float_ex: nil configuration key')
   assert(k~='explosion_cap', 'radiation inherited explosion cap')
   return SYS_GetParam(2,s,k)
  end
  values.arty={hit_absorbation_sect='absorb',explosion_cap=0.3}
  values.absorb={radiation_immunity=0.02}
  belt={item('arty','artefact')}
  for _,prior in ipairs({false,true}) do
   if prior then grok_actor_damage_balancer.get_adb_constants('Explosion') end
   local cap_before=grok_actor_damage_balancer.cap_stat
   local total,cap=sota_stats_tweak_gamma.ui_get_protection(attack(hit.radiation,1),13,12)
   close(total,2);assert(cap==nil)
   assert(grok_actor_damage_balancer.cap_stat==cap_before)
  end
  """)
 def test_parity_all_supported_types_head_body_condition_caps(self):
  self.l.execute("""
  local real=grok_actor_damage_balancer
  for _,cond in ipairs({0,0.5,1}) do
   for _,t in ipairs({0,1,2,4,5,6,7,8,10}) do
    for _,bone in ipairs({13,15}) do
     slots[7]=item('suit','outfit',{[t]=2},cond)
     slots[12]=item('helmet','helmet',{[t]=0.4},cond)
     values.arty={hit_absorbation_sect='absorb',explosion_cap=0.2}
     values.absorb={explosion_immunity=0}; belt={item('arty','artefact')}
     local expected={real.get_protection(attack(t,4),bone,12)}
     local state={}; for k,v in pairs(real) do state[k]=v end
     local actual={sota_stats_tweak_gamma.ui_get_protection(attack(t,4),bone,12)}
     assert(#expected==7 and #actual==7)
     for i=1,7 do close(expected[i],actual[i]) end
     for k,v in pairs(state) do assert(real[k]==v,k) end
    end
   end
  end
  """)
 def test_zero_condition_tooltip(self):
  self.l.execute("close(sota_stats_tweak_gamma.ui_get_outfit_value(item('suit','outfit',{[0]=2},0),nil,'Burn'),0)")
 def test_exception_restores_state(self):
  self.l.execute("local g=grok_actor_damage_balancer; g.headshot=false; g.limiter=nil; g.get_protection=function() g.headshot=1; g.limiter=999; error('test') end; assert(not pcall(sota_stats_tweak_gamma.ui_get_protection,{type=8},13,12)); assert(g.headshot==false and g.limiter==nil)")
 def test_categories_export_and_real_update_stats_with_belt(self):
  self.l.execute("""
  function IsItem(kind,sec) return kind=='artefact' end
  actor.radiation=0
  actor:conditions().V_SatietyPower=function() return 1 end
  utils_ui={stats_table={artefact={power_restore_speed={magnitude=1}},booster={boost_power_restore={magnitude=1}}}}
  local function zeros() return setmetatable({},{__index=function(t,k) rawset(t,k,0);return 0 end}) end
  local dummy={IsShown=function() return false end,SetText=function() end}
  local gui={stat_outfit=zeros(),stat_helm=zeros(),stat_arty=zeros(),stat_boost=zeros(),boost_id={},stat={},stat_list={power={max=1}},RecolorStats=function() end,UpdateStatsBonus=function(self) self.completed=true end}
  for _,name in ipairs({'health','hunger','thirst','sleep','radia','acid','shock','fire','psi','wound','strike','explosion','head_fire_wound','head_br_class','fire_wound','br_class','power'}) do
   gui.stat[name]={base=dummy,text=dummy};gui.stat_list[name]=gui.stat_list[name] or {value_functor=function() return 1 end}
  end
  belt={item('af_kevlar','artefact')}
  ui_inventory.UIInventory.UpdateStats(gui)
  assert(gui.completed);close(gui.stat_arty.br_class,0.01)
  assert(grok_remove_belt_duplicates.categories.af_kevlar=='plate')
  """)
 def test_container_decode_does_not_leak_previous_result(self):
  self.l.execute("local f=grok_remove_belt_duplicates.get_artefact_from_container;assert(f('af_medusa_lead_box')=='af_medusa');assert(f('plain_section')==nil);assert(f(nil)==nil);assert(f('af_dummy_af_iam')=='af_dummy');assert(f('plain_section')==nil);assert(grok_remove_belt_duplicates.res==nil)")
 def test_preview_armor_class_matches_actual_at_all_conditions(self):
  self.l.execute("""
  for _,cond in ipairs({1,0.5,0}) do
   for _,frac in ipairs({0.4,0.333,0.58}) do
    for _,kind in ipairs({'outfit','helmet'}) do
     slots={}; local slot=kind=='outfit' and 7 or 12;local bone=kind=='outfit' and 13 or 15
     local obj=item('gear',kind,{},cond);slots[slot]=obj;values.gear={hit_fraction_actor=frac}
     local results={grok_actor_damage_balancer.get_protection(attack(hit.fire_wound,1),bone,12)}
     local actual=results[kind=='outfit' and 5 or 6]
     close(cond*sota_stats_tweak_gamma.ui_get_outfit_ap_res(obj),actual)
     obj.c=1
     local pristine={grok_actor_damage_balancer.get_protection(attack(hit.fire_wound,1),bone,12)}
     obj.c=cond
     close(sota_stats_tweak_gamma.ui_get_outfit_ap_res(obj,1),pristine[kind=='outfit' and 5 or 6])
    end
   end
  end
  """)
 def test_lua_syntax(self):
  for p in ROOT.glob('*.script'):
   self.l.execute('assert(loadstring(...))',p.read_bytes().decode('latin1'))
if __name__=='__main__': unittest.main(verbosity=2)
