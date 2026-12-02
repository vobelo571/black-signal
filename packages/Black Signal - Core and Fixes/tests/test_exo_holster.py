"""MECH-010: actual SOTA equip/drag handlers with deterministic inventory doubles."""
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime

MOD = Path(__file__).parents[1]
UI = MOD.parent / 'Black Signal - Interface/gamedata/scripts/ui_inventory.script'

class ExoHolsterTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.lua.execute('''
        values={rifle={slot=2,kind='w_rifle',class='WP_AK74'},
          smg={slot=1,kind='w_smg'},pistol={slot=1,kind='w_pistol'},
          shotgun={slot=2,kind='w_shotgun'},sniper={slot=2,kind='w_sniper'},
          wpn_rpk16_scope={slot=2,kind='w_rifle'}, launcher={slot=2,kind='w_rifle',class='WP_RPG7'},
          wpn_m240_scope={slot=2,kind='w_rifle'},heavy={slot=2,kind='w_rifle',weapon_class='heavy_weapon'},
          unknown={slot=2,kind='new_kind'},exo={repair_type='outfit_exo'},proto={repair_type='outfit_heavy'}}
        function SYS_GetParam(_,s,k,d) local v=values[s] and values[s][k]; if v==nil then return d end return v end
        function obj(s,c) return {section=function() return s end,name=function() return s end,
            condition=function() return c or 1 end} end
        function IsWeapon(o) return o and values[o:section()].slot~=nil end
        function IsArtefact() return false end
        function is_empty(t) return next(t)==nil end
        callbacks={}; function RegisterScriptCallback(n,f) callbacks[n]=f end
        now=0;function time_global() return now end
        slots={}; actor={alive=function() return true end,item_in_slot=function(_,i) return slots[i] end,
            move_to_ruck=function(_,o) rucked=o; for i,v in pairs(slots) do if v==o then slots[i]=nil end end end,
            move_to_slot=function(_,o,i) slots[i]=o; placed=i end,make_item_active=function() native_active=true end}
        db={actor=actor}; UIInventory={};ui_inventory={UIInventory=UIInventory}
        ''')
        src = UI.read_text(encoding='latin-1')
        for name, next_name in [('Action_Equip','Action_Attach'),('On_CC_DragDrop','On_CC_Hover')]:
            a=src.index('function UIInventory:'+name+'(')
            b=src.index('function UIInventory:'+next_name+'(', a)
            self.lua.execute(src[a:b])
        self.lua.execute('''
        ui=setmetatable({slot_cell={[1]={1,5},[2]={2,1,3},[3]={3,2}},mode='inventory',
            CheckItem=function(_,o) return o end,PlaySND=function() end,On_Item_Update=function() end,
            Print=function() end,Picker_Ownership=function(_,b,i,o) return b=='picker' and picker_owner or b,i end,
            Cond_Equip=function(_,o,b) return b=='actor_bag' end,
            Item_On_Mode=function() return false end,
            trash={IsShown=function() return false end}}, {__index=UIInventory})
        ui.CC={actor_equ={cell={},GetObj=function(_,i) return slots[i] end,
            GetCell_Focused=function() return 'actor_equ',1,slots[1] end},
            actor_bag={GetObj=function() return moving_obj end,GetCell_Focused=function() end},
            npc_bag={GetObj=function() return moving_obj end,GetCell_Focused=function() end},
            picker={GetObj=function() return moving_obj end,GetCell_Focused=function() end}}
        for i=1,3 do local n=i; ui.CC.actor_equ.cell[i]={IsShown=function() return slots[n]~=nil end} end
        original_map=ui.slot_cell
        slots[7]=obj('exo');slots[2]=obj('pistol');slots[3]=obj('shotgun')
        ''')
        self.lua.execute((MOD/'gamedata/scripts/zzzzz_flx_exo_holster.script').read_text())
        self.lua.execute('on_game_start()')

    def test_equip_and_drag_allow_only_new_small_slot(self):
        self.lua.execute('''
        moving_obj=obj('rifle');ui:Action_Equip(moving_obj,'actor_bag');assert(placed==1)
        assert(ui.slot_cell==original_map and #ui.slot_cell[3]==2)
        slots[1]=nil;placed=nil;ui:On_CC_DragDrop('actor_bag',1);assert(placed==1)
        assert(ui.slot_cell==original_map)
        ''')

    def test_exo_gate_and_category_exclusions(self):
        self.lua.execute('''
        for _,s in ipairs({'rifle','shotgun','sniper'}) do assert(can_use_small_slot(obj(s))) end
        for _,s in ipairs({'wpn_rpk16_scope','wpn_m240_scope','heavy','launcher','unknown'}) do
            assert(not can_use_small_slot(obj(s)));moving_obj=obj(s);placed=nil
            ui:On_CC_DragDrop('actor_bag',1);assert(placed==nil)
        end
        slots[7]=nil;assert(not can_use_small_slot(obj('rifle')))
        slots[7]=obj('proto');assert(not can_use_small_slot(obj('rifle')))
        slots[7]=obj('exo',0);assert(not can_use_small_slot(obj('rifle')))
        ''')

    def test_remove_damage_load_return_to_ruck_and_keep_native_smg(self):
        self.lua.execute('''
        for _,event in ipairs({'actor_item_to_ruck','actor_on_first_update','actor_on_update'}) do
            slots[1]=obj('rifle');local gun=slots[1];slots[7]=nil;now=now+1000
            callbacks[event]();assert(slots[1]==nil and rucked==gun)
        end
        slots[1]=obj('rifle');slots[7]=obj('exo',0);now=now+1000
        callbacks.actor_on_update();assert(slots[1]==nil)
        for _,s in ipairs({'smg','pistol'}) do
            slots[1]=obj(s);local gun=slots[1];slots[7]=nil;validate_equipment();assert(slots[1]==gun)
        end
        ''')

    def test_native_pistol_and_npc_picker_boundaries(self):
        self.lua.execute('''
        slots[7]=nil;ui:Action_Equip(obj('pistol'),'actor_bag');assert(placed==1)
        slots[1]=nil;slots[7]=obj('exo');moving_obj=obj('rifle');placed=nil
        ui:On_CC_DragDrop('npc_bag',1);assert(placed==nil)
        picker_owner='npc_bag';ui:On_CC_DragDrop('picker',1);assert(placed==nil)
        picker_owner='actor_bag';ui:On_CC_DragDrop('picker',1);assert(placed==1)
        ''')

    def test_scoped_map_restored_after_ui_error(self):
        self.lua.execute('''
        ui.CheckItem=function() error('expected') end
        local ok=pcall(ui.Action_Equip,ui,obj('rifle'),'actor_bag')
        assert(not ok and ui.slot_cell==original_map and #ui.slot_cell[3]==2)
        ''')

if __name__=='__main__':unittest.main(verbosity=2)
