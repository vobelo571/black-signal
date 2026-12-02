"""Regression tests against shipped FDDA code, with engine objects mocked.

Set FLX_FDDA_SOURCE_DIR to an unpatched scripts directory to reproduce failures.
"""
import os
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime

SCRIPTS = Path(os.environ.get("FLX_FDDA_SOURCE_DIR", str(
    Path(__file__).resolve().parents[1] / "gamedata/scripts")))


def source(name):
    return (SCRIPTS / name).read_text(encoding="utf-8")


def core():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
    ui_pda_npc_tab={use_view=function() end}
    function RegisterScriptCallback() end
    function UnregisterScriptCallback() end
    function SendCallback() end
    level={remove_cam_effector=function() end}
    game={stop_hud_motion=function() end}
    ''')
    lua.execute(source("lam2.script"))
    lua.execute("lam2=_G")
    return lua


def consuming():
    lua = core()
    lua.execute('''
    mcm_strict_sprinting=true; mcm_strict_mode_enabled=false
    mcm_allow_skip_abuse=false; items_in_use={}; sprint=true
    real_eaten=0; dummy_eaten=0; replacement_entries=0; exits=0
    item={id=function() return 10 end,section=function() return "medkit" end}
    dummy={}
    db={actor={eat=function(_,obj)
        if obj==item then real_eaten=real_eaten+1 end
        if obj==dummy then dummy_eaten=dummy_eaten+1 end
    end,object=function() return dummy end}}
    function IsMoveState() return sprint end
    function alife_create_item() end
    ''')
    text = source("liz_fdda_redone_consumables.script")
    # Use the original animation execute lifecycle, not a reimplementation.
    template_start = text.index("function get_template_action_play_animation_fdda_config")
    execute_start = text.index("        execute = function(self, time)", template_start)
    execute_end = text.index("        exit = function(self)", execute_start)
    execute = text[execute_start:execute_end]
    lua.execute('''
    function get_template_action_play_animation_fdda_config()
        return {tag="consume",can_skip=true,tm=1,duration=3,
        enter=function(self) self:on_enter() end,
        exit=function() exits=exits+1 end,
    ''' + execute + " } end")
    start = text.index("function perform_item_use(obj)")
    end = text.index("function perform_vanilla_item_use(obj)", start)
    lua.execute(text[start:end])
    lua.execute('''
    perform_item_use(item)
    add_action({tag="replacement",enter=function() replacement_entries=replacement_entries+1 end})
    add_action({tag="tail"})
    go_to_next_action()
    ''')
    return lua


def pickup():
    lua = LuaRuntime()
    lua.execute('''
    now=0; objects={}; queued=0; taken=0
    lam2={is_running=function() return false end,get_action_with_tag=function() return nil end,
        get_template_action_play_animation=function() return {} end,
        add_action=function(a) queued=queued+1; action=a end}
    db={actor={active_slot=function() return 0 end,active_detector=function() return nil end,
        take_item=function() taken=taken+1 end}}
    level={object_by_id=function(id) return objects[id] end}
    function time_global() return now end
    item={id=function() return 15 end}
    ''')
    lua.execute(source("liz_fdda_redone_item_pickup.script"))
    return lua


class FDDAActionTests(unittest.TestCase):
    def test_luajit_syntax(self):
        lua = LuaRuntime()
        compile_lua = lua.eval("function(s) assert(loadstring(s)) end")
        for name in ["lam2.script", "liz_fdda_redone_consumables.script",
                     "liz_fdda_redone_item_pickup.script"]:
            compile_lua(source(name))

    def test_purge_preserves_front_inserted_fifo(self):
        lua = core()
        lua.execute('''
        add_action({can_skip=true})
        set_current_action(pop_next_action())
        add_action({name="B"}); add_action({name="C"}); add_action_first({name="A"})
        go_to_next_action=function() end
        stop_all_actions()
        assert(pop_next_action().name=="A", "front action moved behind tail")
        assert(pop_next_action().name=="B")
        assert(pop_next_action().name=="C")
        ''')

    def test_purge_negative_keys_and_skip_callbacks_once(self):
        lua = core()
        lua.execute('''
        skipped=0
        add_action({name="C"}); add_action_first({name="B"}); add_action_first({name="A"})
        add_action({can_skip=true,on_skip=function() skipped=skipped+1 end})
        set_current_action({can_skip=true})
        go_to_next_action=function() end
        stop_all_actions()
        assert(pop_next_action().name=="A")
        assert(pop_next_action().name=="B")
        assert(pop_next_action().name=="C")
        assert(not has_queued_actions() and skipped==1)
        ''')

    def test_sprint_cancel_at_consume_threshold_does_not_eat_real_item(self):
        lua = consuming()
        lua.execute('''
        actor_on_update(nil,1100)
        assert(real_eaten==0, "real item consumed after cancellation")
        assert(dummy_eaten==1, "cancel should clean up dummy exactly once")
        assert(exits==1 and replacement_entries==1)
        assert(get_current_action().tag=="replacement")
        ''')

    def test_sprint_cancel_after_duration_does_not_advance_replacement_twice(self):
        lua = consuming()
        lua.execute('''
        actor_on_update(nil,3100)
        assert(get_current_action().tag=="replacement", "old completion skipped new action")
        assert(get_next_action().tag=="tail")
        assert(real_eaten==0 and dummy_eaten==1)
        ''')

    def test_early_sprint_cancel_keeps_cleanup(self):
        lua = consuming()
        lua.execute('''
        actor_on_update(nil,500)
        assert(real_eaten==0 and dummy_eaten==1)
        assert(exits==1 and replacement_entries==1)
        ''')

    def test_normal_consume_once_then_non_skippable_sprint(self):
        lua = consuming()
        lua.execute('''
        sprint=false
        actor_on_update(nil,1100)
        assert(real_eaten==1 and dummy_eaten==1)
        assert(get_current_action().can_skip==false)
        sprint=true
        actor_on_update(nil,500)
        assert(real_eaten==1 and dummy_eaten==1)
        assert(get_current_action().tag=="consume")
        ''')

    def test_sprint_option_disabled_keeps_ordinary_consumption(self):
        lua = consuming()
        lua.execute('''
        mcm_strict_sprinting=false
        actor_on_update(nil,1100)
        assert(real_eaten==1 and dummy_eaten==1)
        ''')

    def test_missing_pickup_releases_id_for_later_retry(self):
        lua = pickup()
        lua.execute('''
        actor_on_item_before_pickup(item,{})
        action:on_take() -- object disappeared before the take marker
        assert(taken==0)
        now=2000
        objects[15]=item
        actor_on_item_before_pickup(item,{})
        assert(queued==2, "missing object left a permanent ID reservation")
        action:on_take(); assert(taken==1)
        ''')

    def test_live_pickup_once_and_duplicate_request_ignored(self):
        lua = pickup()
        lua.execute('''
        objects[15]=item
        actor_on_item_before_pickup(item,{})
        actor_on_item_before_pickup(item,{})
        assert(queued==1)
        action:on_take(); assert(taken==1)
        now=2000
        actor_on_item_before_pickup(item,{})
        assert(queued==2)
        ''')


if __name__ == "__main__":
    unittest.main(verbosity=2)
