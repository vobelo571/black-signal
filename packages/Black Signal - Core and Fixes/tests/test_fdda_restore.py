"""Real FDDA source regression tests; FDDA_RESTORE_SOURCE may point to a scripts directory."""
import os
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime
ROOT=Path(__file__).resolve().parents[1]
SCRIPTS=Path(os.environ.get('FDDA_RESTORE_SOURCE',ROOT/'gamedata/scripts'))
def source(name):
 p=SCRIPTS/name
 if not p.exists(): p=ROOT.parent/'447- FDDA Redone - lizzardman/gamedata/scripts'/name
 return p.read_text()
def hands():
 lua=LuaRuntime()
 lua.execute("ui_pda_npc_tab={use_view=function() end}; lam2=_G; slot=2; detector={}; db={actor={active_slot=function() return slot end,active_detector=function() return detector end,activate_slot=function(self,n) slot=n end,hide_detector=function() detector=nil end,show_detector=function() detector={} end}}; ui_inventory={}; RegisterScriptCallback=function() end; UnregisterScriptCallback=function() end; level={remove_cam_effector=function() end}")
 lua.execute(source('lam2.script'))
 return lua
def crouching(toggle=False):
 lua=LuaRuntime()
 lua.execute("ui_inventory={start=function() end}; RegisterScriptCallback=function() end; config={['body_search/enable']=true,['body_search/enable_crouch']=true,['body_search/wpn_lower_mode']=0,['body_search/disable_walk']=false}; liz_fdda_redone_mcm={get_config=function(k) return config[k] end}; toggle=false; crouch=false; commands=0; get_console_cmd=function() return toggle end; exec_console_cmd=function(cmd) commands=commands+1; toggle=cmd=='g_crouch_toggle 1' end; IsMoveState=function() return crouch end; IsStalker=function() return false end; db={actor={active_slot=function() return 0 end,active_detector=function() end,actor_look_at_point=function() end}}; device=function() return {cam_pos={y=2}} end; level={press_action=function() crouch=not crouch end,release_action=function() end}; bind_to_dik=function() end; key_bindings={kCROUCH=1}; lam2={get_template_action_play_animation=function() return {} end}; target={position=function() return {y=0} end}")
 lua.globals().toggle=toggle
 lua.execute(source('liz_fdda_redone_body_search.script'));lua.execute('initialize()')
 return lua
class RestoreTests(unittest.TestCase):
 def test_sources_compile(self):
  lua=LuaRuntime();compile=lua.eval('function(s) local f,e=loadstring(s); return f~=nil,e end')
  for name in ['lam2.script','liz_fdda_redone_body_search.script']:
   ok,error=compile(source(name));self.assertTrue(ok,error)
 def test_detector_then_both_preserves_detector(self):
  lua=hands();lua.execute('get_template_action_hide_items_in_hands(1):enter(); get_template_action_hide_items_in_hands(2):enter(); get_template_action_show_items_in_hands():execute(1)')
  self.assertTrue(lua.eval('detector~=nil'));self.assertEqual(lua.eval('slot'),2)
 def test_weapon_then_both_preserves_weapon(self):
  lua=hands();lua.execute('get_template_action_hide_items_in_hands(0):enter(); get_template_action_hide_items_in_hands(2):enter(); get_template_action_show_items_in_hands():execute(1)')
  self.assertEqual(lua.eval('slot'),2);self.assertTrue(lua.eval('detector~=nil'))
 def test_second_hand_preserves_first_without_hiding_unrelated_hand(self):
  lua=hands();lua.execute('get_template_action_hide_items_in_hands(0):enter(); slot=3; get_template_action_hide_items_in_hands(1):enter()')
  self.assertEqual(lua.eval('slot'),3);self.assertEqual(lua.eval('cur_slot'),2)
 def test_initial_single_hand_does_not_touch_other(self):
  for hand in [0,1]:
   lua=hands();lua.execute(f'get_template_action_hide_items_in_hands({hand}):enter()')
   self.assertEqual(lua.eval('slot'),0 if hand==0 else 2)
   self.assertEqual(lua.eval('detector~=nil'),hand==0)
 def test_saved_state_cleared_after_restore_and_abort(self):
  lua=hands();lua.execute('get_template_action_hide_items_in_hands(2):enter(); get_template_action_show_items_in_hands():execute(1)')
  self.assertTrue(lua.eval('cur_slot==nil and det_active==nil'))
  lua.execute('add_action({}); get_template_action_hide_items_in_hands(2):enter(); abort()')
  self.assertTrue(lua.eval('cur_slot==nil and det_active==nil'))
 def test_hold_preference_restored_after_manual_stand(self):
  lua=crouching();lua.execute('get_template_action_looting_start(target,true):on_enter(); crouch=false; get_template_action_looting_end():on_enter()')
  self.assertFalse(lua.eval('toggle'));self.assertFalse(lua.eval('crouch'))
 def test_hold_preference_normal_exit(self):
  lua=crouching();lua.execute('get_template_action_looting_start(target,true):on_enter(); get_template_action_looting_end():on_enter()')
  self.assertFalse(lua.eval('toggle'));self.assertFalse(lua.eval('crouch'))
 def test_toggle_preference_unchanged(self):
  lua=crouching(True);lua.execute('get_template_action_looting_start(target,true):on_enter(); get_template_action_looting_end():on_enter()')
  self.assertTrue(lua.eval('toggle'));self.assertEqual(lua.eval('commands'),0)
 def test_no_crouch_no_preference_write(self):
  lua=crouching();lua.execute("config['body_search/enable_crouch']=false; initialize(); get_template_action_looting_start(target,true):on_enter(); get_template_action_looting_end():on_enter()")
  self.assertEqual(lua.eval('commands'),0)
if __name__=='__main__': unittest.main()
