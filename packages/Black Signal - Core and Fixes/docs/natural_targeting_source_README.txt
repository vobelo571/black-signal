FLX Natural Combat Targeting

Enable this separate mod in MO2. Restart the game after enabling/disabling it.
No new game is required. No files from the original AI mods are replaced.

Behaviour:
- A stalker already fighting a living, currently visible opponent keeps that
  opponent while the actor is unseen and farther than 12 metres away.
- A visible actor, a nearby actor, an actor already being targeted, or an actor
  encountered without another visible opponent remains eligible normally.
- A direct hit from the unseen actor allows retaliation after 1.2 seconds.
  Retaliation stays available for 10 seconds after the latest hit; repeated
  hits do NOT restart the initial delay. The engine's evaluation cache can add
  a short delay (default 200 ms plus per-object jitter).
- Mutants are unaffected. Existing explicit script overrides are respected.

This is a conservative attention/eligibility fix, not a replacement AI or a
rewrite of the engine's numeric threat scoring. In particular, an NPC may still
select the player once the player is visible or has directly attacked it.

Why this implementation:
The local enemy_manager.cpp assigns a hit bonus of 1500 to the actor versus
500 to another NPC, and an inverse-visibility bonus of 900 versus 300.
AlifeTactics/xcombat exposes newer setters for these values, but none of the
installed D:/Anomaly/bin/Anomaly*.exe binaries contains those bindings.
This script therefore uses the existing on_enemy_eval and npc_on_hit_callback
callbacks from the active Stealth Overhaul and axr_main instead of silently
calling unsupported bindings. It never erases NPC sensory memory or changes
faction relations, weapon accuracy, or damage.

In-game checks still needed:
1. Observe two hostile NPC groups fighting. Shoot from cover at >12 m: NPCs
   with a visible opponent should not all instantly switch to the actor.
2. Hit one NPC repeatedly: that NPC must be able to retaliate after the short
   reaction window, even if subsequent shots arrive before 1.2 seconds.
3. Step into sight, approach within 12 m, or let its current opponent die:
   normal targeting should resume.
4. Test companions, scripted missions and a save/load during combat.
