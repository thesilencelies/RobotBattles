# Resource types
| Name | Abbreviation |
|-|-|
| Energy | E |
| Spin | S |
| Pressure | P|
| Drive | M |
| Damage | W |


Resources noted as repeated letter i.e. EE have a symbol drawn for each letter

Resources noted as a number followed by a letter have that number written next to one symbol
Weapons use a **Damage Bar** with 1 to 4 stages instead of resource math; each stage shows the damage dealt at that stage.

# Keywords

Components may have any of the following keywords

| Fragile | If this component takes weapon damage it is destroyed as if it had a durability of 1 |
| Forks | If the opposing robot is in line with the forks during contact, they become raised for this contact (does not work while inverted) |
| Wedge | If this component makes contact, the opponent becomes raised for this contact and reduces base throw strength against this component to 0 (does not work while inverted) |
| Invertible | This component works inverted. |
| Self-right | If a turn ends without contact and this robot is inverted, invert it.|
| Reset | This weapon is inactive the turn after it is used. (this does not cause the robot to be considered knocked out if it is also a self righter) |
| Overhead | This weapon hits a random component along the contact line instead of the outermost. Does not cause a throw. |
| Trigger | If an opposing weapon makes contact this weapon does not attack. |
| Throws X | Unless raised, add X to this attack's throw strength (if X is shown, use the weapon's current damage bar stage). |
| Side | This component is considered to extend across the full side it is on. |


# Todo in the future;
- Big wheels
- shell spinners
- flamethrowers
