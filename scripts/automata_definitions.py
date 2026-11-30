"""
automata_definitions.py

Defines the 20 combat robot blueprints across weight limits 45 and 50,
along with their automata action tables, combat styles, and tactical objectives.
"""

from __future__ import annotations
from typing import Any, Dict, List
from scripts.robot_builder_util import CardPlacement, RobotBlueprint

# Automata action tables for the generated robots
GENERATED_ARCHETYPE_TABLES: Dict[str, Dict[str, List[Dict[str, Any]]]] = {
    "Fast Rammer": {
        "default": [
            {"roll_min": 1, "roll_max": 1, "action": "Face"},
            {"roll_min": 2, "roll_max": 3, "action": "Evade"},
            {"roll_min": 4, "roll_max": 6, "action": "Rush"},
        ]
    },
    "Fast Flanker": {
        "target_not_facing": [
            {"roll_min": 1, "roll_max": 1, "action": "Face"},
            {"roll_min": 2, "roll_max": 2, "action": "Evade"},
            {"roll_min": 3, "roll_max": 6, "action": "Rush"},
        ],
        "target_facing": [
            {"roll_min": 1, "roll_max": 1, "action": "Retreat"},
            {"roll_min": 2, "roll_max": 4, "action": "Evade"},
            {"roll_min": 5, "roll_max": 5, "action": "Face"},
            {"roll_min": 6, "roll_max": 6, "action": "Rush"},
        ],
    },
    "Spin Strike": {
        "charged": [
            {"roll_min": 1, "roll_max": 1, "action": "Face"},
            {"roll_min": 2, "roll_max": 2, "action": "Evade"},
            {"roll_min": 3, "roll_max": 6, "action": "Rush"},
        ],
        "uncharged": [
            {"roll_min": 1, "roll_max": 2, "action": "Retreat"},
            {"roll_min": 3, "roll_max": 4, "action": "Evade"},
            {"roll_min": 5, "roll_max": 5, "action": "Face"},
            {"roll_min": 6, "roll_max": 6, "action": "Rush"},
        ],
    },
    "Kinetic Dominator": {
        "charged": [
            {"roll_min": 1, "roll_max": 1, "action": "Evade"},
            {"roll_min": 2, "roll_max": 6, "action": "Rush"},
        ],
        "uncharged": [
            {"roll_min": 1, "roll_max": 3, "action": "Retreat"},
            {"roll_min": 4, "roll_max": 5, "action": "Evade"},
            {"roll_min": 6, "roll_max": 6, "action": "Face"},
        ],
    },
    "Iron Wall": {
        "target_facing": [
            {"roll_min": 1, "roll_max": 2, "action": "Face"},
            {"roll_min": 3, "roll_max": 5, "action": "Rush"},
            {"roll_min": 6, "roll_max": 6, "action": "Evade"},
        ],
        "target_not_facing": [
            {"roll_min": 1, "roll_max": 1, "action": "Face"},
            {"roll_min": 2, "roll_max": 6, "action": "Rush"},
        ],
    },
    "Defensive Counter": {
        "target_facing": [
            {"roll_min": 1, "roll_max": 1, "action": "Retreat"},
            {"roll_min": 2, "roll_max": 3, "action": "Face"},
            {"roll_min": 4, "roll_max": 6, "action": "Rush"},
        ],
        "target_not_facing": [
            {"roll_min": 1, "roll_max": 1, "action": "Evade"},
            {"roll_min": 2, "roll_max": 6, "action": "Rush"},
        ],
    },
    "Adaptive Balanced": {
        "full_spin": [
            {"roll_min": 1, "roll_max": 1, "action": "Retreat"},
            {"roll_min": 2, "roll_max": 2, "action": "Face"},
            {"roll_min": 3, "roll_max": 3, "action": "Evade"},
            {"roll_min": 4, "roll_max": 6, "action": "Rush"},
        ],
        "sub_spin": [
            {"roll_min": 1, "roll_max": 2, "action": "Retreat"},
            {"roll_min": 3, "roll_max": 4, "action": "Evade"},
            {"roll_min": 5, "roll_max": 5, "action": "Face"},
            {"roll_min": 6, "roll_max": 6, "action": "Rush"},
        ],
    },
    "Wide Sweep": {
        "full_spin": [
            {"roll_min": 1, "roll_max": 1, "action": "Face"},
            {"roll_min": 2, "roll_max": 3, "action": "Evade"},
            {"roll_min": 4, "roll_max": 6, "action": "Rush"},
        ],
        "sub_spin": [
            {"roll_min": 1, "roll_max": 2, "action": "Retreat"},
            {"roll_min": 3, "roll_max": 4, "action": "Evade"},
            {"roll_min": 5, "roll_max": 6, "action": "Face"},
        ],
    },
    "Grapple & Grind": {
        "default": [
            {"roll_min": 1, "roll_max": 1, "action": "Face"},
            {"roll_min": 2, "roll_max": 2, "action": "Evade"},
            {"roll_min": 3, "roll_max": 6, "action": "Rush"},
        ]
    },
    "Flipper Pin": {
        "default": [
            {"roll_min": 1, "roll_max": 1, "action": "Retreat"},
            {"roll_min": 2, "roll_max": 2, "action": "Face"},
            {"roll_min": 3, "roll_max": 6, "action": "Rush"},
        ]
    },
}
