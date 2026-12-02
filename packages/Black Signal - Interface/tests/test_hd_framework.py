import unittest
from pathlib import Path
from lupa.luajit21 import LuaRuntime
ROOT=Path(__file__).resolve().parents[1]/"gamedata/scripts"
def method(text,start,end): return text[text.index(start):text.index(end,text.index(start))]
class HDTests(unittest.TestCase):
 def test_all_scripts_compile(self):
  lua=LuaRuntime(); compile=lua.eval("function(s,n) local f,e=loadstring(s,n); return f~=nil,e end")
  for p in ROOT.glob("*.script"):
   ok,err=compile(p.read_bytes(),str(p));self.assertTrue(ok,err)
 def test_marker_namespace_activates_sota(self):
  lua=LuaRuntime();lua.execute('local this={}; zz_hd_inventory_icons_patches=this; setmetatable(this,{__index=_G}); setfenv(1,this)\n'+(ROOT/'zz_hd_inventory_icons_patches.script').read_text())
  self.assertTrue(lua.eval('type(zz_hd_inventory_icons_patches)=="table"'))
  for name in ['utils_ui.script','z_aaa_rax_icon_override_mcm.script','utils_ui_icon_rotation_fix_mcm.script']:
   self.assertIn('zz_hd_inventory_icons_patches',(ROOT/name).read_text())
 def test_sorting_hd_fit_and_override_priority(self):
  lua=LuaRuntime();lua.execute("utils_ui={UICellContainer={}}; utils_xml={get_item_axis=function() return {w=8,h=4} end}; scale=4; SYS_GetParam=function() return scale end")
  s=(ROOT/'zzz_rax_sortingplus_mcm.script').read_text();lua.execute(method(s,'function utils_ui.UICellContainer.FindFreeCell','utils_ui.UICellContainer.OnKeyboardBase'))
  lua.execute("cell={cols=3,grid={1},rKind={row=1}, Print=function() end, IsFreeRoom=function() return true end, TakeRoom=function(self,r,c,w,h) return w,h end}; find=utils_ui.UICellContainer.FindFreeCell")
  self.assertEqual(lua.eval("find(cell,nil,'hd')"),(2,1))
  lua.execute("scale=1");self.assertFalse(lua.eval("find(cell,nil,'legacy')"))
  lua.execute("aaa_rax_icon_override_mcm={icon_override={section_exist=function() return true end,r_float_ex=function() return 4 end}}")
  self.assertEqual(lua.eval("find(cell,nil,'override')"),(2,1))
 def test_meat_stack_and_sota_fallback(self):
  lua=LuaRuntime();lua.execute("UICellItem={}; objects={}; level={object_by_id=function(id) return objects[id] end}; meat_spoiling={meats={meat=true},expiration_time={cooked=100},expiration_table={[1]={duration=80},[2]={duration=20}}}; function obj(id,sec,cond) local o={id=function() return id end,section=function() return sec end,condition=function() return cond end}; objects[id]=o; return o end; obj(1,'meat',1); obj(2,'meat',0.1)")
  s=(ROOT/'utils_ui.script').read_text();lua.execute(method(s,'function UICellItem:UseMeatSortingLogic','function UICellItem:Set('))
  lua.execute("cell=setmetatable({ID=1,childs={[1]=1,[2]=1}},{__index=UICellItem})")
  self.assertEqual(lua.eval('cell:FindChildIdByBestCondition(99)'),2)
  lua.execute("cell.childs={}");self.assertEqual(lua.eval('cell:FindChildIdByBestCondition(99)'),99)
  lua.execute("cell.childs=nil");self.assertEqual(lua.eval('cell:FindChildIdByBestCondition(99)'),99)
  lua.execute("obj(1,'tool',0.2);obj(2,'tool',0.9);cell.childs={[1]=1,[2]=1}");self.assertEqual(lua.eval('cell:FindChildIdByBestCondition(99)'),2)
 def test_addchild_keeps_earliest_meat_on_top(self):
  lua=LuaRuntime();lua.execute("UICellItem={}; objects={}; level={object_by_id=function(id) return objects[id] end}; meat_spoiling={meats={meat=true},expiration_time={cooked=100},expiration_table={[1]={duration=80},[2]={duration=20}}}; IsAmmo=function() return false end; function obj(id) local o={id=function() return id end,section=function() return 'meat' end,condition=function() return 1 end}; objects[id]=o; return o end; obj(1);obj(2)")
  text=(ROOT/'utils_ui.script').read_text();lua.execute(method(text,'function UICellItem:UseMeatSortingLogic','function UICellItem:Set('));lua.execute(method(text,'function UICellItem:AddChild','function UICellItem:PopChild'))
  lua.execute("cell=setmetatable({ID=1,showcase=0,container={},Set=function(self,o) self.ID=o:id() end,Update=function() end},{__index=UICellItem}); cell:AddChild(objects[2])")
  self.assertEqual(lua.eval('cell.ID'),2);self.assertEqual(lua.eval('cell.childs[1]'),1)
 def test_preserves_effective_hooks_and_excludes_418(self):
  self.assertFalse((ROOT/'icon_overlayer_mcm.script').exists())
  s=(ROOT/'meat_spoiling.script').read_text()
  for token in ['build_desc_footer','Picker_Toggle','new_get_param']:self.assertIn(token,s)
  s=(ROOT/'zzz_rax_sortingplus_mcm.script').read_text()
  for token in ['UIIbaseHL','UIIbaseUHL','local cellupdate']:self.assertIn(token,s)
if __name__=='__main__':unittest.main()
