from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime

ROOT = Path(__file__).resolve().parents[1]

class VisibleWaitTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.lua.execute("""
            now, skipped, released = 0, 0, 0
            AC_ID = 1
            db = {actor = {alive = function() return true end, id = function() return 1 end}}
            ui_inventory = {UIInventory = {Name_Custom = function() end, Action_Custom = function() end}}
            level = {change_game_time = function(d,h,m) assert(d==0 and h==0 and m==1); skipped=skipped+m end}
            function time_global() return now end
            function hide_hud_inventory() end
            function alife_release_id(id) released=released+1 end
            function RegisterScriptCallback() end
            function item(section)
                return {section=function() return section end, id=function() return 20 end,
                    parent=function() return db.actor end}
            end
        """)
        self.lua.execute((ROOT / 'gamedata/scripts/Wait.script').read_text(encoding='utf-8'))

    def test_durations_and_no_duplicate_consumption(self):
        for section, minutes in [('cards',60),('journal',120),('porn',180),('porn2',180)]:
            self.setUp()
            self.lua.execute(f"""
                wait(item('{section}')); wait(item('{section}'))
                assert(released==1 and skipped==0)
                for i=1,{minutes} do now=now+50; actor_on_update() end
                assert(skipped=={minutes})
                now=now+10000; actor_on_update(); assert(skipped=={minutes})
                wait(item('cards')); assert(released==2)
            """)

    def test_lag_never_batches_large_jump_and_death_stops(self):
        self.lua.execute("""
            wait(item('cards')); now=100000; actor_on_update(); assert(skipped==1)
            actor_on_update(); assert(skipped==1)
            db.actor.alive=function() return false end
            now=now+50; actor_on_update(); assert(skipped==1)
        """)

    def test_save_load_resumes_without_spending_again(self):
        self.lua.execute("""
            wait(item('cards')); now=50; actor_on_update()
            data={}; save_state(data); assert(data.flx_visible_wait_remaining==59)
            cancel_wait(); load_state(data)
            wait(item('cards')); assert(released==1)
            for i=1,59 do now=now+50; actor_on_update() end
            assert(skipped==60 and released==1)
            load_state({}); now=now+100; actor_on_update(); assert(skipped==60)
        """)

    def test_invalid_items_do_not_spend_or_wait(self):
        self.lua.execute("""
            wait(item('bread')); wait(nil)
            local other=item('cards'); other.parent=function() return nil end; wait(other)
            now=1000; actor_on_update(); assert(skipped==0 and released==0)
        """)

if __name__ == '__main__':
    unittest.main()
