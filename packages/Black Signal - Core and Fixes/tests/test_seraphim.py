"""Run shipped ADB with the real PBA Seraphim death handler, using engine doubles.

FLX_ADB_TEST_SOURCE may select the pre-fix ADB for regression reproduction.
"""
import os
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime
from test_damage_resistance import SETUP, SCRIPTS


class SeraphimTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.lua.execute(SETUP)
        self.lua.execute('flx_damage_math = {}; setmetatable(flx_damage_math,{__index=_G})')
        self.lua.execute('setfenv(assert(loadstring(...)),flx_damage_math)()',
                         (SCRIPTS / 'flx_damage_math.script').read_text())
        source = Path(os.environ.get('FLX_ADB_TEST_SOURCE', str(SCRIPTS / 'grok_actor_damage_balancer.script')))
        self.lua.execute(source.read_text(encoding='utf-8-sig'))
        pba = (SCRIPTS / 'perk_based_artefacts.script').read_text(encoding='utf-8-sig')
        start = pba.index('af_serofim = function(actor, artefact_count, artefact_ids, artefact_names, whoID, flags)')
        stop = pba.index('\n\tend\n\n}', start) + len('\n\tend')
        self.lua.execute(pba[start:stop])
        self.lua.execute(r'''
        function trace(...) end
        function disable_input() end
        bind_stalker_ext={}
        function actor:is_talking() return false end
        function actor:active_item() return nil end
        local console={get_bool=function() return true end,get_float=function() return 1 end,
                       execute=function(...) end}
        function get_console() return console end
        function add_cam_effector(...) end
        function add_pp_effector(...) end
        function add_simple_timed_effect(...) end
        function CreateTimeEvent(...) end
        function set_psy_health(...) end
        function alife_release_id(id) released=id end
        c_id_ppe={actor_death=1,rcom_actor_death_quick=2}
        artefact_props={af_serofim={ignore_all_damage_function=function() end,
            ignore_enemy_on_down_function=function() end,ironman_death_count=0}}
        perk_based_artefacts.artefact_on_before_hit_functions={}
        perk_based_artefacts.artefact_on_hit_functions={}
        perk_based_artefacts.artefact_on_before_death_functions={af_serofim=af_serofim}
        death_calls=0; hit_calls=0; death_incoming={}
        perk_based_artefacts.process_artefacts=function(t,...)
            if t==perk_based_artefacts.artefact_on_before_death_functions then
                death_calls=death_calls+1
                local who,flags=...
                death_incoming[death_calls]=flags.ret_value
                if equipped then af_serofim(actor,1,{42},{'af_serofim'},who,flags) end
            elseif t==perk_based_artefacts.artefact_on_hit_functions then hit_calls=hit_calls+1 end
        end
        function lethal()
            actor.health=0.4
            local h=attack(hit.explosion,1)
            shit_booster(h,13)
            return h
        end
        ''')

    def test_no_artifact_still_takes_lethal_damage(self):
        self.lua.execute('''
        equipped=false
        lethal()
        assert(death_calls==1 and actor.health<0)
        assert(bhs_damage>0 and hit_calls==1)
        ''')

    def test_real_seraphim_revives_without_second_damage(self):
        self.lua.execute('''
        equipped=true
        slots[7]=item('suit','outfit',{[8]=0.1})
        local h=lethal()
        close(actor.health,0.5)
        close(slots[7].c,1)
        assert(released==42 and actor_is_dying==true)
        assert(bhs_damage==nil and hit_calls==0 and h.power==0)
        ''')

    def test_already_dying_cancels_without_new_revive(self):
        self.lua.execute('''
        equipped=true; actor_is_dying=true
        local h=lethal()
        close(actor.health,0.4)
        assert(actor.writes==0 and released==nil)
        assert(bhs_damage==nil and hit_calls==0 and h.power==0)
        ''')

    def test_death_cancellation_does_not_leak_into_next_hit(self):
        self.lua.execute('''
        equipped=true
        lethal()
        equipped=false; actor_is_dying=false
        lethal()
        assert(death_calls==2 and death_incoming[1]==true and death_incoming[2]==true)
        assert(actor.health<0 and hit_calls==1)
        ''')


if __name__ == '__main__':
    unittest.main(verbosity=2)
