## Automata actions
The actions available to the automata are:
- Rush - Drive at the opponent at full speed (turning towards the opponent as required)
- Face - Rotate on the spot to face their opponent
- Retreat - Move away from opponent while facing them
- Evade - move forwards and perpendicular to the line between the robots - if both ways are clear choose at random

There are several archetypes, from which automata normally choose.

*Note on weapon power:* Automata consider themselves at max power unless they have an active multi-stage weapon whose damage marker is not at the final stage of its damage bar (e.g. if their weapons are down they use the max power action tables).

## Full rush
No flow chart - always same table
| Roll | Action |
| 1 | Retreat |
| 2 | Face |
| 3 | Evade |
| 4-6 | Rush  |

## Spin up
If the weapon's damage marker is on stage 2 or higher:
| Roll | Action |
| 1 | Face |
| 2 | Evade |
| 3-6 | Rush  |
else:
| Roll | Action |
| 1-2 | Retreat |
| 3 | Face |
| 4-5 | Evade |
| 6 | Rush  |

## Balanced
If weapon is at max power (final stage of its damage bar):
| Roll | Action |
| 1 | Retreat |
| 2 | Face |
| 3 | Evade |
| 4-6 | Rush  |
else
| Roll | Action |
| 1 | Retreat |
| 2-3 | Evade |
| 4 | Face |
| 5-6 | Rush  |

## Flank
If opposing robot is not facing toward it
| Roll | Action |
| 1 | Retreat |
| 2-3 | Evade |
| 4-6 | Rush  |
else
| Roll | Action |
| 1 | Retreat |
| 2-4 | Evade |
| 5 | Face |
| 6 | Rush  |




## Fast Rammer
High-tempo pursuit archetype: closes distance relentlessly with minimal retreats.
| Roll | Action |
| 1 | Face |
| 2-3 | Evade |
| 4-6 | Rush |

## Fast Flanker
High-mobility angle-hunting archetype:
If opposing robot is not facing toward it:
| Roll | Action |
| 1 | Face |
| 2 | Evade |
| 3-6 | Rush |
else:
| Roll | Action |
| 1 | Retreat |
| 2-4 | Evade |
| 5 | Face |
| 6 | Rush |

## Spin Strike
Patient kinetic weapon archetype that charges up before striking:
If the weapon's damage marker is on stage 2 or higher:
| Roll | Action |
| 1 | Face |
| 2 | Evade |
| 3-6 | Rush |
else:
| Roll | Action |
| 1-2 | Retreat |
| 3-4 | Evade |
| 5 | Face |
| 6 | Rush |

## Kinetic Dominator
Aggressive heavyweight spinner archetype:
If weapon is charged (damage marker on stage 2 or higher):
| Roll | Action |
| 1 | Evade |
| 2-6 | Rush |
else:
| Roll | Action |
| 1-3 | Retreat |
| 4-5 | Evade |
| 6 | Face |

## Iron Wall
Frontal defense and wedge engagement archetype:
If opposing robot is facing toward it:
| Roll | Action |
| 1-2 | Face |
| 3-5 | Rush |
| 6 | Evade |
else:
| Roll | Action |
| 1 | Face |
| 2-6 | Rush |

## Defensive Counter
Defensive opportunist that deflects attacks before counter-rushing:
If opposing robot is facing toward it:
| Roll | Action |
| 1 | Retreat |
| 2-3 | Face |
| 4-6 | Rush |
else:
| Roll | Action |
| 1 | Evade |
| 2-6 | Rush |

## Adaptive Balanced
Full-spectrum hybrid combatant:
If weapon is at max power (final stage of its damage bar):
| Roll | Action |
| 1 | Retreat |
| 2 | Face |
| 3 | Evade |
| 4-6 | Rush |
else:
| Roll | Action |
| 1-2 | Retreat |
| 3-4 | Evade |
| 5 | Face |
| 6 | Rush |

## Wide Sweep
Wide drum/disc sweeping engagement:
If weapon is at max power (final stage of its damage bar):
| Roll | Action |
| 1 | Face |
| 2-3 | Evade |
| 4-6 | Rush |
else:
| Roll | Action |
| 1-2 | Retreat |
| 3-4 | Evade |
| 5-6 | Face |

## Grapple & Grind
Control and clamping claw archetype:
| Roll | Action |
| 1 | Face |
| 2 | Evade |
| 3-6 | Rush |

## Flipper Pin
Aggressive lifting arm and wedge control archetype:
| Roll | Action |
| 1 | Retreat |
| 2 | Face |
| 3-6 | Rush |

# Per automata allocation
| Bot | Weight Class | Archetype | Style |
| - | - | - | - |
| Vyper_flipper | Baseline (45) | Full Rush | Control / Flipper |
| Vyper_spinner | Baseline (45) | Spin Up | Offense / Spinner |
| Beater_wide | Baseline (45) | Balanced | Mixed / Drum |
| Nightwing_wide | Baseline (46) | Balanced | Mixed / Disc |
| Chonk | Baseline (46) | Spin Up | All Offense / Bar |
| Billet HammerSaw | Baseline (46) | Flank | Offense / Hammer Saw |
| Sparrow Crusher | Baseline (46) | Flank | Control / Crusher |
| Velocity_45 | 45 | Fast Rammer | Fast |
| Razor_45 | 45 | Fast Rammer | Fast |
| Reaper_45 | 45 | Fast Flanker | Fast |
| Oblivion_45 | 45 | Kinetic Dominator | All Offense |
| Maelstrom_45 | 45 | Spin Strike | All Offense |
| Goliath_45 | 45 | Spin Strike | All Offense |
| Bastion_45 | 45 | Defensive Counter | Heavy Defence |
| Aegis_45 | 45 | Defensive Counter | Heavy Defence |
| Vanguard_45 | 45 | Adaptive Balanced | Mixed |
| Eclipse_45 | 45 | Defensive Counter | Mixed |
| Specter_45 | 45 | Adaptive Balanced | Mixed |
| Valkyrie_45 | 45 | Defensive Counter | Mixed |
| Pincer_45 | 45 | Flipper Pin | Control/Grappler |
| Trebuchet_45 | 45 | Flipper Pin | Control/Grappler |
| Mantis_45 | 45 | Grapple & Grind | Control/Grappler |
| Thunderbolt_50 | 50 | Adaptive Balanced | Fast |
| Tempest_50 | 50 | Adaptive Balanced | Fast |
| Harbinger_50 | 50 | Fast Flanker | Fast |
| Devastator_50 | 50 | Spin Strike | All Offense |
| Cataclysm_50 | 50 | Spin Strike | All Offense |
| Colossus_50 | 50 | Defensive Counter | Heavy Defence |
| Juggernaut_50 | 50 | Iron Wall | Heavy Defence |
| Paladin_50 | 50 | Iron Wall | Heavy Defence |
| Centurion_50 | 50 | Defensive Counter | Mixed |
| Chimera_50 | 50 | Balanced | Mixed |
| Avalanche_50 | 50 | Adaptive Balanced | Mixed |
| Executioner_50 | 50 | Defensive Counter | Mixed |
| Kraken_50 | 50 | Grapple & Grind | Control/Grappler |
| Catapult_50 | 50 | Flipper Pin | Control/Grappler |
| Scorpion_50 | 50 | Grapple & Grind | Control/Grappler |
| Vortex_55 | 55 | Adaptive Balanced | Fast |
| Zephyr_55 | 55 | Adaptive Balanced | Fast |
| Wraith_55 | 55 | Fast Flanker | Fast |
| Ragnarok_55 | 55 | Spin Strike | All Offense |
| Titan_55 | 55 | Adaptive Balanced | All Offense |
| Cyclone_55 | 55 | Spin Strike | All Offense |
| Fortress_55 | 55 | Iron Wall | Heavy Defence |
| Brawler_55 | 55 | Iron Wall | Heavy Defence |
| Glacier_55 | 55 | Defensive Counter | Mixed |
| Phantom_55 | 55 | Adaptive Balanced | Mixed |
| Inquisitor_55 | 55 | Defensive Counter | Mixed |
| Leviathan_55 | 55 | Flipper Pin | Control/Grappler |
| Ballista_55 | 55 | Flipper Pin | Control/Grappler |
| Hydra_55 | 55 | Flipper Pin | Control/Grappler |
| Hyperion_60 | 60 | Adaptive Balanced | Fast |
| Supernova_60 | 60 | Adaptive Balanced | Fast |
| Revenant_60 | 60 | Adaptive Balanced | Fast |
| Apocalypse_60 | 60 | Kinetic Dominator | All Offense |
| Behemoth_60 | 60 | Kinetic Dominator | All Offense |
| Hurricane_60 | 60 | Spin Strike | All Offense |
| Citadel_60 | 60 | Defensive Counter | Heavy Defence |
| Overlord_60 | 60 | Defensive Counter | Heavy Defence |
| Monolith_60 | 60 | Defensive Counter | Mixed |
| Warden_60 | 60 | Wide Sweep | Mixed |
| Sovereign_60 | 60 | Defensive Counter | Mixed |
| Gargantuan_60 | 60 | Flipper Pin | Control/Grappler |
| Siege_60 | 60 | Flipper Pin | Control/Grappler |
| Manticore_60 | 60 | Flipper Pin | Control/Grappler |


