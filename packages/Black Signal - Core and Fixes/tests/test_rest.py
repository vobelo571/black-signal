"""LuaJIT 2.1 behavioural tests; mocks do not replace in-game validation."""
from pathlib import Path
import unittest

from lupa.luajit21 import LuaRuntime

SCRIPTS = Path(__file__).resolve().parents[1] / "gamedata" / "scripts"

MOCKS = r'''
now, realtime, sleeping, radiation = 1000, 0, false, 0
objects, inventory, callbacks = {}, {}, {}
fields = {"m_fHealthRestoreSpeed", "m_fRadiationRestoreSpeed",
 "m_fSatietyRestoreSpeed", "m_fPowerRestoreSpeed", "m_fBleedingRestoreSpeed"}
function make_art(id, name)
 local art = {}
 for i, key in ipairs(fields) do art[key] = (i == 1 and -1 or i) * 0.01 end
 local obj = { art = art, _id = id, _name = name or "artifact" }
 function obj:id() return self._id end
 function obj:name() return self._name end
 function obj:cast_Artefact() return self.art end
 function obj:section() return "af_test" end
 function obj:condition() return 0.75 end
 function obj:parent() return db.actor end
 function obj:position() return db.actor:position() end
 objects[id] = obj
 table.insert(inventory, obj)
 return obj
end
db = {actor = {}}
function db.actor:iterate_inventory(fn)
 for _, obj in ipairs(inventory) do fn(self, obj) end
end
function db.actor:has_info(info) return info == "actor_is_sleeping" and sleeping end
function db.actor:position() return {distance_to_sqr = function() return 0 end} end
function db.actor:change_radiation(value) radiation = radiation + value end
game = {get_game_time = function()
 return {diffSec = function(_, start) return now - start end}
end}
level = {
 get_start_time = function() return 0 end,
 object_by_id = function(id) return objects[id] end,
 change_game_time = function(d, h, m) now = now + d*86400 + h*3600 + m*60 end
}
function time_global() return realtime end
function RegisterScriptCallback(name, fn) callbacks[name] = fn end
function advance(seconds, milliseconds)
 now = now + seconds
 realtime = realtime + milliseconds
end
function finish_pause()
 advance(6, 1001)
 flx_artefact_rest.actor_on_update()
 flx_artefact_rest.actor_on_update()
 flx_artefact_rest.actor_on_update()
end
art = make_art(1)
'''


class RestTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(MOCKS)
        loader = self.lua.eval("""function(source)
            local env = setmetatable({}, {__index = _G})
            setfenv(assert(loadstring(source)), env)()
            return env
        end""")
        self.lua.globals().flx_artefact_rest = loader(
            (SCRIPTS / "flx_artefact_rest.script").read_text(encoding="utf-8")
        )
        self.lua.execute("flx_artefact_rest.on_game_start()")

    def run_lua(self, source):
        self.lua.execute(source)

    def test_all_scripts_compile_on_luajit(self):
        compile_lua = self.lua.eval("function(s, n) assert(loadstring(s, n)) end")
        for path in SCRIPTS.glob("*.script"):
            compile_lua(path.read_text(encoding="utf-8"), str(path))

    def test_skip_freezes_clock_and_all_restore_fields(self):
        self.run_lua('''
        level.change_game_time(0, 8, 0)
        assert(now == 29800)
        assert(flx_artefact_rest.clock() == 1000)
        for _, key in ipairs(fields) do assert(art.art[key] == 0) end
        finish_pause()
        assert(not flx_artefact_rest.is_suspended())
        assert(flx_artefact_rest.clock() == 1000)
        assert(art.art.m_fHealthRestoreSpeed == -0.01)
        assert(art.art.m_fRadiationRestoreSpeed == 0.02)
        advance(12, 2000)
        assert(flx_artefact_rest.clock() == 1012)
        ''')

    def test_repeated_skip_preserves_original_rates(self):
        self.run_lua('''
        level.change_game_time(0, 1, 0)
        advance(3, 500)
        level.change_game_time(0, 2, 0)
        assert(flx_artefact_rest.clock() == 1000)
        finish_pause()
        assert(flx_artefact_rest.clock() == 1000)
        assert(art.art.m_fHealthRestoreSpeed == -0.01)
        ''')

    def test_sleep_flag_holds_pause_until_waking(self):
        self.run_lua('''
        sleeping = true
        flx_artefact_rest.actor_on_update()
        for i=1,10 do advance(6,1001); flx_artefact_rest.actor_on_update() end
        assert(flx_artefact_rest.is_suspended())
        assert(flx_artefact_rest.clock() == 1000)
        sleeping = false
        finish_pause()
        assert(not flx_artefact_rest.is_suspended())
        assert(art.art.m_fHealthRestoreSpeed == -0.01)
        ''')

    def test_elapsed_wall_time_alone_does_not_unmute(self):
        self.run_lua('''
        level.change_game_time(0,1,0)
        advance(6,10000)
        flx_artefact_rest.actor_on_update()
        flx_artefact_rest.actor_on_update()
        assert(art.art.m_fHealthRestoreSpeed == 0)
        flx_artefact_rest.actor_on_update()
        assert(art.art.m_fHealthRestoreSpeed == -0.01)
        ''')

    def test_save_load_preserves_adjusted_clock(self):
        self.run_lua('''
        level.change_game_time(0,8,0)
        advance(3,500)
        data = {}
        flx_artefact_rest.save_state(data)
        flx_artefact_rest.load_state(data)
        assert(flx_artefact_rest.clock() == 1000)
        assert(art.art.m_fHealthRestoreSpeed == -0.01)
        level.change_game_time(0,1,0)
        finish_pause()
        assert(flx_artefact_rest.clock() == 1000)
        data = {}; flx_artefact_rest.save_state(data)
        flx_artefact_rest.load_state(data)
        assert(flx_artefact_rest.clock() == 1000)
        ''')

    def test_reused_object_id_does_not_receive_old_values(self):
        self.run_lua('''
        level.change_game_time(0,1,0)
        inventory = {}
        replacement = make_art(1, "different artifact")
        replacement.art.m_fHealthRestoreSpeed = 0.25
        finish_pause()
        assert(replacement.art.m_fHealthRestoreSpeed == 0.25)
        ''')

    def test_destroy_restores_rates(self):
        self.run_lua('''
        level.change_game_time(0,1,0)
        flx_artefact_rest.actor_on_net_destroy()
        assert(art.art.m_fHealthRestoreSpeed == -0.01)
        assert(not flx_artefact_rest.is_suspended())
        ''')

    def test_zero_skip_does_not_pause(self):
        self.run_lua('''
        level.change_game_time(0,0,0)
        assert(not flx_artefact_rest.is_suspended())
        assert(art.art.m_fHealthRestoreSpeed == -0.01)
        ''')

    def test_repeated_start_does_not_wrap_twice(self):
        self.run_lua('''
        original_wrapper = level.change_game_time
        flx_artefact_rest.on_game_start()
        assert(level.change_game_time == original_wrapper)
        level.change_game_time(0,1,0)
        assert(now == 4600)
        finish_pause()
        assert(flx_artefact_rest.clock() == 1000)
        ''')

    def test_new_game_after_destroy_resets_clock_without_load_callback(self):
        self.run_lua('''
        level.change_game_time(0,8,0)
        finish_pause()
        data = {}; flx_artefact_rest.save_state(data)
        saved_game_time = now
        flx_artefact_rest.actor_on_net_destroy()
        now = 50
        flx_artefact_rest.on_game_start()
        assert(flx_artefact_rest.clock() == 50)
        now = saved_game_time
        flx_artefact_rest.load_state(data)
        assert(flx_artefact_rest.clock() == 1000)
        ''')

    def test_radiation_guard_preserves_no_rad_cache(self):
        # Execute the exact shipped binder update, without unrelated UI startup.
        source = (SCRIPTS / "zz_item_artefact.script").read_text(encoding="utf-8")
        start = source.index("item_artefact.artefact_binder.update = function")
        end = source.index("item_artefact.artefact_binder.net_destroy =", start)
        self.run_lua('''
        item_artefact = {artefact_binder = {}}
        object_binder = {update = function() end}
        cond_t, dist_t = {[1] = 0.75}, {}
        function SYS_GetParam() return "i_arty" end
        function in_actor_ruck() return true end
        rad_tg_step, rad_factor = 300, 0.5
        binder = {object = art, first_call = false, _tmr_rad = 0}
        ''')
        self.run_lua(source[start:end])
        self.run_lua('''
        level.change_game_time(0,8,0)
        realtime = 500
        item_artefact.artefact_binder.update(binder, 100)
        assert(binder.no_rad == nil)
        assert(radiation == 0)
        finish_pause()
        item_artefact.artefact_binder.update(binder, 100)
        assert(binder.no_rad == false)
        assert(radiation == 0.01)
        ''')


if __name__ == "__main__":
    unittest.main(verbosity=2)
