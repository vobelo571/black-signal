"""MECH-009 regressions against the actual FFT override, using LuaJIT."""
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime

SCRIPTS = Path(__file__).resolve().parents[1] / 'gamedata/scripts'
TEXT = (SCRIPTS / 'game_fast_travel.script').read_text(encoding='utf-8-sig')
START = TEXT.index('-- MECH-009: the preference')
END = TEXT.index('\nfunction damage_gear_condition', START)
TIMER = TEXT[START:END]
START = TEXT.index('function advance_trip_time(')
END = TEXT.index('\nfunction validate_dest_position', START)
ADVANCE = TEXT[START:END]

MOCKS = '''
option, disguise_enabled, use_disguise_fix = true, true, true
writes, updates, clears, forwards = {}, 0, 0, 0
ui_options = {get=function(key)
 if key == "gameplay/disguise/state" then return disguise_enabled end
 return option
end}
axr_main = {config={w_value=function(self,section,key,value)
 assert(section=="options" and key=="gameplay/disguise/stay_time")
 writes[#writes+1]={value=value}
 option=value == true
end}}
gameplay_disguise = {
 update_settings=function() updates=updates+1 end,
 delet_memory=function() clears=clears+1 end
}
function dl() end
function vl() end
function distance_to_duration() return {h=1,m=7,t=67} end
db={actor={set_can_be_harmed=function(self,value) harmed=value end}}
level={change_game_time=function(d,h,m)
 assert(d==0 and h==1 and m==7)
 assert(option==false)
 forwards=forwards+1
 if fail_time then error("test time-forward failure") end
end}
surge,psy={},{ }
surge_manager={get_surge_manager=function() return surge end}
psi_storm_manager={get_psi_storm_manager=function() return psy end}
level_weathers={get_weather_manager=function()
 return {forced_weather_change=function() weather_updated=true end}
end}
'''


class FastTravelDisguiseTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.lua.execute(MOCKS)
        self.lua.execute(TIMER)
        self.lua.execute(ADVANCE)

    def test_full_script_compiles_and_only_one_definition(self):
        self.lua.globals().source = TEXT
        self.lua.execute('assert(loadstring(source))')
        self.assertEqual(TEXT.count('function set_disguise_timer('), 1)

    def test_true_preference_roundtrip_and_repeated_end(self):
        self.lua.execute('''
        set_disguise_timer(false); assert(option==false)
        set_disguise_timer(true); assert(option==true)
        assert(#writes==2 and updates==2 and clears==1)
        set_disguise_timer(true); assert(option==true and #writes==2 and clears==1)
        assert(writes[1].value==false and writes[2].value==true)
        ''')

    def test_false_preference_remains_false(self):
        self.lua.execute('''
        option=false; set_disguise_timer(false); set_disguise_timer(true)
        assert(option==false and #writes==2 and writes[2].value==false)
        ''')

    def test_nested_suspend_restores_only_on_outer_end(self):
        self.lua.execute('''
        set_disguise_timer(false); set_disguise_timer(false)
        assert(#writes==1)
        set_disguise_timer(true); assert(option==false and #writes==1 and clears==0)
        set_disguise_timer(true); assert(option==true and #writes==2 and clears==1)
        ''')

    def test_disabled_feature_does_not_write_or_clear_memory(self):
        for flag in ('use_disguise_fix', 'disguise_enabled'):
            self.lua.execute(f'{flag}=false; set_disguise_timer(false); set_disguise_timer(true); '
                             f'assert(#writes==0 and clears==0); {flag}=true')

    def test_restore_ignores_changed_feature_toggle(self):
        self.lua.execute('''
        set_disguise_timer(false); use_disguise_fix=false; disguise_enabled=false
        set_disguise_timer(true); assert(option==true and #writes==2)
        ''')

    def test_normal_time_forward_restores_before_return(self):
        self.lua.execute('''
        local result=advance_trip_time("gt",1000,true,false)
        assert(option==true and forwards==1 and harmed==true)
        assert(result.t==67 and surge.time_forwarded and psy.time_forwarded and weather_updated)
        ''')

    def test_time_forward_error_restores_and_propagates(self):
        self.lua.execute('''
        fail_time=true
        local ok,err=pcall(advance_trip_time,"gt",1000,true,false)
        assert(not ok and tostring(err):find("test time%-forward failure"))
        assert(option==true and harmed==true and #writes==2)
        assert(not weather_updated and not surge.time_forwarded)
        set_disguise_timer(true); assert(#writes==2)
        ''')

    def test_nested_time_forward_error_preserves_outer_snapshot(self):
        self.lua.execute('''
        set_disguise_timer(false); fail_time=true
        assert(not pcall(advance_trip_time,"gt",1000,true,false))
        assert(option==false and #writes==1)
        set_disguise_timer(true); assert(option==true and #writes==2)
        ''')

    def test_unmatched_end_and_missing_preference_do_not_write(self):
        self.lua.execute('''
        set_disguise_timer(true); assert(#writes==0 and clears==0)
        option=nil; set_disguise_timer(false); set_disguise_timer(true)
        assert(#writes==0 and clears==0)
        ''')

    def test_transition_follows_synchronous_restore_in_source(self):
        start = TEXT.index('function map_spot_menu_property_clicked(')
        section = TEXT[start:TEXT.index('-- Callbacks and misc system functions', start)]
        self.assertLess(section.index('advance_trip_time('), section.index('ChangeLevel('))


if __name__ == '__main__':
    unittest.main(verbosity=2)
