#!/usr/bin/env python3
"""
generate_print_and_play.py

Master Print and Play (PnP) generator for Robot Battles.
Produces two publication-ready PDF documents:
1. build/robot_battles_pnp_a4.pdf (16 pages A4 Landscape, 1:1 True Scale):
   - Pages 1-6: All Component and Weapon Cards (56x87mm US card size + 2.5mm bleed, 4x2 grid).
   - Pages 7-11: Movement Action Cards (36 cards: 2 full player decks of 18 cards, 4x2 grid).
   - Page 12: Core Movement Templates (Straight, Spin Disc, Pivot Fan, 50mm scale bar).
   - Page 13: Forward Curves 1 (Medium Curve, Sharp Curve, 50mm scale bar).
   - Page 14: Forward Curves 2 & Arena Weapon Templates (Gentle Curve, Circle, Large Circle, Line, Bar, Prongs).
   - Page 15: Arena Miniatures & Tokens (P1 & P2 Triangle, Square, Wide robots; Weapon Damage Bar Markers & Status tokens).
   - Page 16: Mat-Scale Linear Weapon Clearance Templates (1 Tile = 140mm: Bar, Prongs, Line, 1u Radius Ruler).

2. build/robot_battles_pnp_a3.pdf (12 pages A3 / Half-A2 Landscape, 1:1 True Scale):
   - Pages 1-3: Robot Chassis Mats (Square A3, Wide Half-A2, Triangle A3).
   - Pages 4-10: Pre-built Baseline Automata Sheets (5x A3, 2x Half-A2).
   - Page 11: Mat-Scale Circle Weapon Clearance Template (r = 1u = 140mm, Ø280mm, A3).
   - Page 12: Mat-Scale Large Circle Weapon Clearance Template (r = 2u = 280mm, 90° Sweep / 4-Piece Disc, A3).

Usage:
    python scripts/generate_print_and_play.py [--force-rebuild-cards] [--clean]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = REPO_ROOT / "build"
CARD_BUILD_DIR = REPO_ROOT / "cardCreation" / "build"
TEMPLATES_DIR = REPO_ROOT / "movement_templates"
CHASSIS_DIR = REPO_ROOT / "chassisSheets"
AUTOMATA_DIR = REPO_ROOT / "automata"


TEMPLATES_LATEX_SOURCE = r"""\documentclass{article}
\usepackage{amsmath,amssymb}
\usepackage{tikz}
\usepackage{graphicx}
\usepackage{geometry}
\geometry{a4paper, landscape, margin=0mm}
\pagestyle{empty}
\usetikzlibrary{calc,patterns,arrows.meta}

\definecolor{primaryDark}{HTML}{1A202C}
\definecolor{accentBlue}{HTML}{2B6CB0}
\definecolor{arenaRed}{HTML}{C53030}
\definecolor{amberNote}{HTML}{D69E2E}
\definecolor{boxBorder}{HTML}{CBD5E0}
\definecolor{boxBg}{HTML}{F7FAFC}
\definecolor{textDark}{HTML}{2D3748}

\def\rbTeamBlue{blue}
\def\rbTeamRed{red}
\def\rbTeamGhost{ghost}
\def\rbWeaponBar{bar}
\def\rbWeaponDisc{disc}
\def\rbWeaponForks{forks}
\def\rbTrue{true}

\pgfkeys{
  /rbchassis/.is family, /rbchassis,
  team/.store in = \rbTeam,
  weapon/.store in = \rbWeapon,
  arrow/.store in = \rbArrow,
  center/.store in = \rbCenter,
  blue/.style = {team = blue},
  red/.style = {team = red},
  ghost/.style = {team = ghost},
}

\newcommand{\rbApplyStyle}{%
  \ifx\rbTeam\rbTeamGhost
    \def\rbBodyFill{gray!15}%
    \def\rbBodyDraw{gray!60}%
    \def\rbFadedFill{gray!10}%
    \def\rbFadedDraw{gray!35}%
    \def\rbWheelFill{gray!45}%
    \def\rbWheelDraw{gray!65}%
    \def\rbArrowDraw{gray!60}%
    \def\rbLineWidth{0.9pt}%
    \def\rbLineType{dashed}%
  \else
    \ifx\rbTeam\rbTeamRed
      \def\rbBodyFill{arenaRed!20}%
      \def\rbBodyDraw{arenaRed}%
      \def\rbFadedFill{arenaRed!15}%
      \def\rbFadedDraw{arenaRed!50}%
      \def\rbWheelFill{primaryDark}%
      \def\rbWheelDraw{primaryDark!80!black}%
      \def\rbArrowDraw{green!60!black}%
      \def\rbLineWidth{1.3pt}%
      \def\rbLineType{solid}%
    \else
      \def\rbBodyFill{accentBlue!25}%
      \def\rbBodyDraw{accentBlue}%
      \def\rbFadedFill{accentBlue!15}%
      \def\rbFadedDraw{accentBlue!50}%
      \def\rbWheelFill{primaryDark}%
      \def\rbWheelDraw{primaryDark!80!black}%
      \def\rbArrowDraw{green!60!black}%
      \def\rbLineWidth{1.3pt}%
      \def\rbLineType{solid}%
    \fi
  \fi
}

\newcommand{\chassisSquare}[5][blue]{%
  \begingroup
  \pgfkeys{/rbchassis, team=blue, weapon=none, arrow=true, center=true, #1}%
  \rbApplyStyle
  \begin{scope}[shift={(#2,#3)}, rotate={-(#4)}, scale={(#5)}]
    \fill[\rbWheelFill, draw=\rbWheelDraw, line width=0.4pt] (-0.99, -0.68) rectangle (-0.85, -0.22);
    \fill[\rbWheelFill, draw=\rbWheelDraw, line width=0.4pt] (-0.99,  0.22) rectangle (-0.85,  0.68);
    \fill[\rbWheelFill, draw=\rbWheelDraw, line width=0.4pt] ( 0.85, -0.68) rectangle ( 0.99, -0.22);
    \fill[\rbWheelFill, draw=\rbWheelDraw, line width=0.4pt] ( 0.85,  0.22) rectangle ( 0.99,  0.68);
    \draw[fill=\rbBodyFill, draw=\rbBodyDraw, line width=\rbLineWidth, \rbLineType, rounded corners=2pt]
      (-0.92, -0.92) rectangle (0.92, 0.92);
    \ifx\rbCenter\rbTrue
      \fill[primaryDark] (0, 0) circle [radius=0.08];
    \fi
    \ifx\rbWeapon\rbWeaponBar
      \draw[line width=2.4pt, draw=arenaRed] (-0.75, 0.92) -- (0.75, 0.92);
    \fi
    \ifx\rbWeapon\rbWeaponDisc
      \fill[arenaRed] (0, 0.92) circle [radius=0.14];
    \fi
    \ifx\rbArrow\rbTrue
      \draw[-{Triangle[width=2.4mm,length=3.2mm]}, line width=1.4pt, draw=\rbArrowDraw]
        (0, -0.35) -- (0, 0.65);
    \fi
  \end{scope}%
  \endgroup
}

\newcommand{\chassisWide}[5][blue]{%
  \begingroup
  \pgfkeys{/rbchassis, team=blue, weapon=none, arrow=true, center=true, #1}%
  \rbApplyStyle
  \begin{scope}[shift={(#2,#3)}, rotate={-(#4)}, scale={(#5)}]
    \fill[\rbWheelFill, draw=\rbWheelDraw, line width=0.4pt] (-1.99, -0.30) rectangle (-1.85, 0.30);
    \fill[\rbWheelFill, draw=\rbWheelDraw, line width=0.4pt] ( 1.85, -0.30) rectangle ( 1.99, 0.30);
    \draw[fill=\rbBodyFill, draw=\rbBodyDraw, line width=\rbLineWidth, \rbLineType, rounded corners=2pt]
      (-1.92, -0.42) rectangle (1.92, 0.42);
    \ifx\rbCenter\rbTrue
      \fill[primaryDark] (0, 0) circle [radius=0.08];
    \fi
    \ifx\rbWeapon\rbWeaponDisc
      \fill[arenaRed] (0, 0.42) circle [radius=0.14];
    \fi
    \ifx\rbWeapon\rbWeaponForks
      \draw[line width=2pt, draw=amberNote!90!black] (-1.05, 0.42) -- (-0.50, 0.42);
      \draw[line width=2pt, draw=amberNote!90!black] ( 0.50, 0.42) -- ( 1.05, 0.42);
    \fi
    \ifx\rbWeapon\rbWeaponBar
      \draw[line width=2.4pt, draw=arenaRed] (-1.50, 0.42) -- (1.50, 0.42);
    \fi
    \ifx\rbArrow\rbTrue
      \draw[-{Triangle[width=2.4mm,length=3.2mm]}, line width=1.4pt, draw=\rbArrowDraw]
        (0, -0.25) -- (0, 0.32);
    \fi
  \end{scope}%
  \endgroup
}

\newcommand{\chassisTriangle}[5][blue]{%
  \begingroup
  \pgfkeys{/rbchassis, team=blue, weapon=none, arrow=true, center=true, #1}%
  \rbApplyStyle
  \begin{scope}[shift={(#2,#3)}, rotate={-(#4)}, scale={(#5)}]
    \fill[\rbFadedFill] (-1.5, -0.5) rectangle (1.5, 0.5);
    \fill[\rbFadedFill] (-0.5,  0.5) rectangle (0.5, 1.5);
    \draw[\rbFadedDraw, dashed, line width=0.4pt]
      (-1.5, -0.5) -- (1.5, -0.5) -- (1.5, 0.5) -- (0.5, 0.5) --
      (0.5, 1.5) -- (-0.5, 1.5) -- (-0.5, 0.5) -- (-1.5, 0.5) -- cycle;
    \draw[\rbFadedDraw, dashed, line width=0.3pt] (-0.5, -0.5) -- (-0.5, 0.5);
    \draw[\rbFadedDraw, dashed, line width=0.3pt] ( 0.5, -0.5) -- ( 0.5, 0.5);
    \draw[\rbFadedDraw, dashed, line width=0.3pt] (-0.5,  0.5) -- ( 0.5, 0.5);
    \fill[\rbWheelFill, draw=\rbWheelDraw, line width=0.4pt] (-1.47, -0.30) rectangle (-1.33, 0.30);
    \fill[\rbWheelFill, draw=\rbWheelDraw, line width=0.4pt] ( 1.33, -0.30) rectangle ( 1.47, 0.30);
    \draw[fill=\rbBodyFill, draw=\rbBodyDraw, line width=\rbLineWidth, \rbLineType, line join=round]
      (-1.40, -0.42) -- (1.40, -0.42) -- (1.40, 0.40) -- (0.0, 1.45) -- (-1.40, 0.40) -- cycle;
    \ifx\rbCenter\rbTrue
      \fill[primaryDark] (0, 0) circle [radius=0.08];
    \fi
    \ifx\rbWeapon\rbWeaponBar
      \draw[line width=2.4pt, draw=arenaRed] (-0.45, 1.08) -- (0.0, 1.45) -- (0.45, 1.08);
    \fi
    \ifx\rbWeapon\rbWeaponDisc
      \fill[arenaRed] (0, 1.45) circle [radius=0.14];
    \fi
    \ifx\rbArrow\rbTrue
      \draw[-{Triangle[width=2.4mm,length=3.2mm]}, line width=1.4pt, draw=\rbArrowDraw]
        (0, -0.05) -- (0, 1.15);
    \fi
  \end{scope}%
  \endgroup
}

\begin{document}

% ==============================================================================
% PAGE 1 (Overall Page 7): CORE MOVEMENT TEMPLATES
% ==============================================================================
\noindent
\begin{tikzpicture}[x=1mm, y=1mm]
  \useasboundingbox (0, 0) rectangle (297, 210);

  % Header
  \node[anchor=north west] at (15, 202) {\sffamily\bfseries\Large ROBOT BATTLES --- MOVEMENT TEMPLATES (CORE)};
  \node[anchor=north west] at (15, 195) {\sffamily\small 100\% True Scale (Do not scale/shrink when printing). Cut along template outer border.};

  % Scale Bar
  \draw[line width=1.5pt] (225, 200) -- (275, 200);
  \draw[line width=1.0pt] (225, 197) -- (225, 203);
  \draw[line width=1.0pt] (275, 197) -- (275, 203);
  \node[anchor=north] at (250, 197) {\sffamily\scriptsize\bfseries 50 mm SCALE BAR};

  % Straight Template: length 220mm, width 85mm
  \node[anchor=north west, inner sep=0pt] at (15, 188) {\includegraphics[angle=-90, width=220mm]{movement_templates/straight.png}};

  % Spin Disc (bottom left) - 90mm x 90mm
  \node[anchor=south west, inner sep=0pt] at (15, 6) {\includegraphics[width=90mm, height=90mm]{movement_templates/spin.png}};

  % Pivot Fan (bottom right) - 150mm x 85mm
  \node[anchor=south west, inner sep=0pt] at (125, 6) {\includegraphics[width=150mm, height=85mm]{movement_templates/pivot.png}};
\end{tikzpicture}
\newpage

% ==============================================================================
% PAGE 2 (Overall Page 8): FORWARD CURVES 1 (MEDIUM & SHARP)
% ==============================================================================
\noindent
\begin{tikzpicture}[x=1mm, y=1mm]
  \useasboundingbox (0, 0) rectangle (297, 210);

  % Header
  \node[anchor=north west] at (15, 202) {\sffamily\bfseries\Large ROBOT BATTLES --- MOVEMENT TEMPLATES (FORWARD CURVES 1)};
  \node[anchor=north west] at (15, 195) {\sffamily\small 100\% True Scale. Flip face-down for left turns ($R > L$). Align front bumper flush with baseline.};

  % Scale Bar
  \draw[line width=1.5pt] (225, 200) -- (275, 200);
  \draw[line width=1.0pt] (225, 197) -- (225, 203);
  \draw[line width=1.0pt] (275, 197) -- (275, 203);
  \node[anchor=north] at (250, 197) {\sffamily\scriptsize\bfseries 50 mm SCALE BAR};

  % Medium Curve Template: width 159mm, height 150mm
  \node[anchor=south west, inner sep=0pt] at (15, 20) {\includegraphics[width=159mm, height=150mm]{movement_templates/curve_medium.png}};

  % Sharp Curve Template: 195mm x 108mm, rotated 90 deg -> 108mm wide x 195mm high
  \node[anchor=south west, inner sep=0pt] at (182, 5) {\includegraphics[angle=90, width=108mm]{movement_templates/curve_sharp.png}};
\end{tikzpicture}
\newpage

% ==============================================================================
% PAGE 3 (Overall Page 9): FORWARD CURVES 2 & WEAPONS
% ==============================================================================
\noindent
\begin{tikzpicture}[x=1mm, y=1mm]
  \useasboundingbox (0, 0) rectangle (297, 210);

  % Header
  \node[anchor=north west] at (145, 203) {\sffamily\bfseries\Large ROBOT BATTLES --- GENTLE CURVE \& WEAPONS};
  \node[anchor=north west] at (145, 196) {\sffamily\small 100\% True Scale. Cut along borders. Red zones indicate active strikes.};

  % Scale Bar
  \draw[line width=1.5pt] (225, 188) -- (275, 188);
  \draw[line width=1.0pt] (225, 185) -- (225, 191);
  \draw[line width=1.0pt] (275, 185) -- (275, 191);
  \node[anchor=north] at (250, 185) {\sffamily\scriptsize\bfseries 50 mm SCALE BAR};

  % Gentle Curve Template: 144.7mm x 204.7mm
  \node[anchor=south west, inner sep=0pt] at (5, 2) {\includegraphics[width=144.7mm, height=204.7mm]{movement_templates/curve_gentle.png}};

  % WEAPON TEMPLATES SECTION
  \node[anchor=north west] at (145, 178) {\sffamily\bfseries\large WEAPON \& ACTIVE AREA TEMPLATES};

  % 1. Circle Template (Radius 22mm, Diameter 44mm)
  \begin{scope}[shift={(172, 138)}]
    \draw[line width=0.5pt, gray!40, dashed] (-25, -25) rectangle (25, 25);
    \draw[line width=2.5pt, draw=red!80!black, fill=red!10] (0, 0) circle (22mm);
    \draw[fill=black] (0, 0) circle (3.5mm);
    \node[anchor=north] at (0, -25.5) {\sffamily\scriptsize\bfseries Circle (44mm)};
  \end{scope}

  % 2. Large Circle Template (Radius 30mm, Diameter 60mm)
  \begin{scope}[shift={(242, 138)}]
    \draw[line width=0.5pt, gray!40, dashed] (-33, -33) rectangle (33, 33);
    \draw[line width=3.0pt, draw=red!80!black, fill=red!10] (0, 0) circle (30mm);
    \draw[line width=1.2pt, draw=red!80!black, dashed] (0, 0) circle (22mm);
    \draw[fill=black, rounded corners=1.5mm] (-6, -6) rectangle (6, 6);
    \draw[fill=white] (0, 0) circle (1.5mm);
    \node[anchor=north] at (0, -33.5) {\sffamily\scriptsize\bfseries Large Circle (60mm)};
  \end{scope}

  % 3. Bar Template (48mm x 18mm)
  \begin{scope}[shift={(172, 75)}]
    \draw[line width=0.5pt, gray!40, dashed] (-27, -15) rectangle (27, 15);
    \draw[fill=black, draw=black] (-24, -9) rectangle (24, 3);
    \draw[fill=red!80!black, draw=red!90!black, line width=0.8pt] (-24, 3) rectangle (24, 9);
    \node[anchor=north] at (0, -15.5) {\sffamily\scriptsize\bfseries Bar (48$\times$18mm)};
  \end{scope}

  % 4. Line Template (8mm x 32mm)
  \begin{scope}[shift={(210, 75)}]
    \draw[line width=0.5pt, gray!40, dashed] (-8, -20) rectangle (8, 20);
    \draw[fill=black, draw=black] (-4, -16) rectangle (4, -4);
    \draw[fill=red!80!black, draw=red!90!black, line width=0.8pt] (-4, -4) rectangle (4, 16);
    \node[anchor=north] at (0, -20.5) {\sffamily\scriptsize\bfseries Line (8$\times$32mm)};
  \end{scope}

  % 5. Prongs Template (48mm wide, 34mm deep)
  \begin{scope}[shift={(252, 75)}]
    \draw[line width=0.5pt, gray!40, dashed] (-27, -20) rectangle (27, 20);
    \draw[fill=black, draw=black] (-24, -16) rectangle (24, -8);
    \draw[fill=black, draw=black] (-24, -8) rectangle (-12, 4);
    \draw[fill=red!80!black, draw=red!90!black, line width=0.8pt] (-24, 4) rectangle (-12, 16);
    \draw[fill=black, draw=black] (12, -8) rectangle (24, 4);
    \draw[fill=red!80!black, draw=red!90!black, line width=0.8pt] (12, 4) rectangle (24, 16);
    \node[anchor=north] at (0, -20.5) {\sffamily\scriptsize\bfseries Prongs (48$\times$32mm)};
  \end{scope}

  % Notes at bottom
  \node[anchor=south west, text width=145mm] at (145, 8) {
    \sffamily\scriptsize
    \textbf{Usage Instructions:}\\
    $\bullet$ \textbf{Gentle Curve Template:} Use for high-speed mild curves (L3 R2, L4 R3, L5 R4). Flip face-down for left turns.\\
    $\bullet$ \textbf{Weapon Templates:} Attach or place at front/center of robot miniature during combat. When robot contacts opponent, active red zone triggers weapon strike.
  };
\end{tikzpicture}
\newpage

% ==============================================================================
% PAGE 4 (Overall Page 10): ARENA MINIATURES & TOKENS
% ==============================================================================
\noindent
\begin{tikzpicture}[x=1mm, y=1mm]
  \useasboundingbox (0, 0) rectangle (297, 210);

  % Header
  \node[anchor=north west] at (15, 203) {\sffamily\bfseries\Large ROBOT BATTLES --- ARENA MINIATURES \& TOKENS};
  \node[anchor=north west] at (15, 196) {\sffamily\small 100\% True Scale. Cut along dashed boxes. Place on arena grid to execute movement.};

  % Scale Bar
  \draw[line width=1.5pt] (225, 201) -- (275, 201);
  \draw[line width=1.0pt] (225, 198) -- (225, 204);
  \draw[line width=1.0pt] (275, 198) -- (275, 204);
  \node[anchor=north] at (250, 198) {\sffamily\scriptsize\bfseries 50 mm SCALE BAR};

  % Section: Player 1 (Blue)
  \node[anchor=north west] at (15, 186) {\sffamily\bfseries\large PLAYER 1 / TEAM A (BLUE)};

  % P1 Triangle
  \begin{scope}[shift={(55, 145)}]
    \draw[line width=0.5pt, gray!40, dashed] (-33, -25) rectangle (33, 25);
    \chassisTriangle[blue]{0}{-10}{0}{20}
    \node[anchor=center, textDark] at (0, -29) {\sffamily\scriptsize\bfseries P1 TRIANGLE};
  \end{scope}

  % P1 Square
  \begin{scope}[shift={(135, 145)}]
    \draw[line width=0.5pt, gray!40, dashed] (-23, -25) rectangle (23, 25);
    \chassisSquare[blue]{0}{0}{0}{20}
    \node[anchor=center, textDark] at (0, -29) {\sffamily\scriptsize\bfseries P1 SQUARE};
  \end{scope}

  % P1 Wide
  \begin{scope}[shift={(225, 145)}]
    \draw[line width=0.5pt, gray!40, dashed] (-43, -15) rectangle (43, 15);
    \chassisWide[blue]{0}{0}{0}{20}
    \node[anchor=center, textDark] at (0, -19) {\sffamily\scriptsize\bfseries P1 WIDE};
  \end{scope}

  % Section: Player 2 / Automaton (Red)
  \node[anchor=north west] at (15, 96) {\sffamily\bfseries\large PLAYER 2 / AUTOMATON (RED)};

  % P2 Triangle
  \begin{scope}[shift={(55, 55)}]
    \draw[line width=0.5pt, gray!40, dashed] (-33, -25) rectangle (33, 25);
    \chassisTriangle[red]{0}{-10}{0}{20}
    \node[anchor=center, textDark] at (0, -29) {\sffamily\scriptsize\bfseries P2 TRIANGLE};
  \end{scope}

  % P2 Square
  \begin{scope}[shift={(135, 55)}]
    \draw[line width=0.5pt, gray!40, dashed] (-23, -25) rectangle (23, 25);
    \chassisSquare[red]{0}{0}{0}{20}
    \node[anchor=center, textDark] at (0, -29) {\sffamily\scriptsize\bfseries P2 SQUARE};
  \end{scope}

  % P2 Wide
  \begin{scope}[shift={(225, 78)}]
    \draw[line width=0.5pt, gray!40, dashed] (-43, -15) rectangle (43, 15);
    \chassisWide[red]{0}{0}{0}{20}
    \node[anchor=center, textDark] at (0, -19) {\sffamily\scriptsize\bfseries P2 WIDE};
  \end{scope}

  % Tokens Section (Bottom Right)
  \node[anchor=north west] at (190, 48) {\sffamily\bfseries\small GAME COUNTERS \& TOKENS};

  % Weapon Damage Bar Markers (4 tokens)
  \foreach \i/\label in {0/P1, 1/P1, 2/P2, 3/P2} {
    \begin{scope}[shift={(198 + \i*22, 34)}]
      \ifnum \i < 2
        \draw[fill=accentBlue!20, draw=accentBlue, line width=1.2pt] (0, 0) circle (6.5mm);
        \node[anchor=center, accentBlue] at (0, 1.5) {\sffamily\tiny\bfseries DMG};
        \node[anchor=center, accentBlue] at (0, -2.2) {\sffamily\tiny\bfseries \label};
      \else
        \draw[fill=arenaRed!20, draw=arenaRed, line width=1.2pt] (0, 0) circle (6.5mm);
        \node[anchor=center, arenaRed] at (0, 1.5) {\sffamily\tiny\bfseries DMG};
        \node[anchor=center, arenaRed] at (0, -2.2) {\sffamily\tiny\bfseries \label};
      \fi
    \end{scope}
  }

  % Damage tokens (4 tokens)
  \foreach \i/\val in {0/DAM, 1/DAM, 2/DEST, 3/DEST} {
    \begin{scope}[shift={(198 + \i*22, 14)}]
      \ifnum \i < 2
        \draw[fill=orange!25, draw=orange!90!black, line width=1.2pt] (0, 0) circle (8mm);
        \node[anchor=center, orange!90!black] at (0, 0) {\sffamily\tiny\bfseries DAMAGED};
      \else
        \draw[fill=red!25, draw=red!90!black, line width=1.2pt] (0, 0) circle (8mm);
        \node[anchor=center, red!90!black] at (0, 0) {\sffamily\tiny\bfseries DESTROYED};
      \fi
    \end{scope}
  }
\end{tikzpicture}
\newpage

% ==============================================================================
% PAGE 5 (Overall Page 16): MAT-SCALE LINEAR WEAPON CLEARANCE TEMPLATES (1u = 140mm)
% ==============================================================================
\noindent
\begin{tikzpicture}[x=1mm, y=1mm]
  \useasboundingbox (0, 0) rectangle (297, 210);

  % Header
  \node[anchor=north west] at (8.5, 205) {\sffamily\bfseries\Large ROBOT BATTLES --- MAT-SCALE WEAPON TEMPLATES (1 TILE = 140 mm)};
  \node[anchor=north west] at (8.5, 198) {\sffamily\small 100\% True Scale for Chassis Mats. Align crosshair on weapon card center to check overlap \& clearance.};

  % 50mm Scale Bar (top right)
  \draw[line width=1.5pt] (238, 202) -- (288, 202);
  \draw[line width=1.0pt] (238, 199) -- (238, 205);
  \draw[line width=1.0pt] (288, 199) -- (288, 205);
  \node[anchor=north] at (263, 199) {\sffamily\scriptsize\bfseries 50 mm SCALE BAR};

  % 1. BAR TEMPLATE (2.0u x 0.2u = 280mm x 28mm), centered at (148.5, 174)
  \begin{scope}[shift={(148.5, 174)}]
    % Cut border & body
    \draw[line width=0.6pt, gray!55, dashed] (-142, -16) rectangle (142, 16);
    % Rear inert half (-14..0) and front active half (0..+14)
    \fill[black!10] (-140, -14) rectangle (140, 0);
    \fill[red!18] (-140, 0) rectangle (140, 14);
    \draw[line width=1.5pt, draw=red!80!black] (-140, -14) rectangle (140, 14);
    \draw[line width=0.8pt, draw=red!70!black, dashed] (-140, 0) -- (140, 0);
    % Half-tile tick marks
    \foreach \tx in {-70, 70} {
      \draw[line width=0.6pt, gray!70, dashed] (\tx, -14) -- (\tx, 14);
    }
    % Center crosshair
    \draw[line width=1.0pt, primaryDark] (-6, 0) -- (6, 0) (0, -6) -- (0, 6);
    \fill[primaryDark] (0, 0) circle (1.8mm);
    \fill[white] (0, 0) circle (0.6mm);
    % Labels
    \node[anchor=west, font=\sffamily\scriptsize\bfseries, text=red!80!black] at (-136, 7) {FRONT ACTIVE HALF};
    \node[anchor=east, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (136, -7) {BAR (2.0u $\times$ 0.2u = 280 $\times$ 28 mm)};
    \node[anchor=south, font=\sffamily\tiny\bfseries, text=primaryDark] at (0, 2.2) {CARD CENTER};
  \end{scope}

  % 2. PRONGS TEMPLATE (two 140x28mm lines spaced 140mm apart -> 168mm x 140mm), centered at (96, 81)
  \begin{scope}[shift={(96, 81)}]
    \draw[line width=0.6pt, gray!55, dashed] (-86, -72) rectangle (86, 72);
    % Connecting center alignment bridge (so cutout stays one piece)
    \fill[gray!12] (-56, -5) rectangle (56, 5);
    \draw[line width=0.7pt, gray!60, dashed] (-56, -5) -- (56, -5) (-56, 5) -- (56, 5);
    % Left Prong (center x = -70, x in [-84, -56], y in [-70, +70])
    \fill[black!10] (-84, -70) rectangle (-56, 0);
    \fill[red!18] (-84, 0) rectangle (-56, 70);
    \draw[line width=1.5pt, draw=red!80!black] (-84, -70) rectangle (-56, 70);
    \draw[line width=0.8pt, draw=red!70!black, dashed] (-84, 0) -- (-56, 0);
    \node[rotate=90, font=\sffamily\scriptsize\bfseries, text=red!80!black] at (-70, 35) {ACTIVE (FRONT)};
    \node[rotate=90, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (-70, -35) {LEFT PRONG};
    % Right Prong (center x = +70, x in [+56, +84], y in [-70, +70])
    \fill[black!10] (56, -70) rectangle (84, 0);
    \fill[red!18] (56, 0) rectangle (84, 70);
    \draw[line width=1.5pt, draw=red!80!black] (56, -70) rectangle (84, 70);
    \draw[line width=0.8pt, draw=red!70!black, dashed] (56, 0) -- (84, 0);
    \node[rotate=90, font=\sffamily\scriptsize\bfseries, text=red!80!black] at (70, 35) {ACTIVE (FRONT)};
    \node[rotate=90, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (70, -35) {RIGHT PRONG};
    % Center crosshair on bridge
    \draw[line width=1.0pt, primaryDark] (-6, 0) -- (6, 0) (0, -6) -- (0, 6);
    \fill[primaryDark] (0, 0) circle (1.8mm);
    \fill[white] (0, 0) circle (0.6mm);
    \node[anchor=south, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (0, 7) {PRONGS (Mat Scale)};
    \node[anchor=north, font=\sffamily\tiny, text=textDark, align=center] at (0, -7) {1.0u (140 mm) spacing\\168 $\times$ 140 mm overall\\Align dot on weapon card center};
  \end{scope}

  % 3. LINE TEMPLATE (1.0u x 0.2u = 140mm x 28mm, vertical), centered at (208, 81)
  \begin{scope}[shift={(208, 81)}]
    \draw[line width=0.6pt, gray!55, dashed] (-16, -72) rectangle (16, 72);
    \fill[black!10] (-14, -70) rectangle (14, 0);
    \fill[red!18] (-14, 0) rectangle (14, 70);
    \draw[line width=1.5pt, draw=red!80!black] (-14, -70) rectangle (14, 70);
    \draw[line width=0.8pt, draw=red!70!black, dashed] (-14, 0) -- (14, 0);
    % Center crosshair
    \draw[line width=1.0pt, primaryDark] (-6, 0) -- (6, 0) (0, -6) -- (0, 6);
    \fill[primaryDark] (0, 0) circle (1.8mm);
    \fill[white] (0, 0) circle (0.6mm);
    \node[rotate=90, font=\sffamily\scriptsize\bfseries, text=red!80!black] at (0, 38) {FRONT ACTIVE};
    \node[rotate=90, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (0, -38) {LINE (140 $\times$ 28 mm)};
  \end{scope}

  % 4. 1-TILE (140mm) CIRCLE RADIUS CHECK STRIP + NOTES (right side, x in [236, 288])
  \begin{scope}[shift={(262, 81)}]
    % Radius ruler strip: 140mm tall x 22mm wide (for quick Circle r=1u checks on A4)
    \draw[line width=0.6pt, gray!55, dashed] (-22, -72) rectangle (24, 72);
    \fill[amberNote!12] (-20, -70) rectangle (2, 70);
    \draw[line width=1.3pt, draw=primaryDark] (-20, -70) rectangle (2, 70);
    \draw[line width=0.8pt, primaryDark, dashed] (-20, 0) -- (2, 0);
    \fill[primaryDark] (-9, -70) circle (1.8mm);
    \fill[white] (-9, -70) circle (0.6mm);
    \node[rotate=90, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (-9, 0) {CIRCLE RADIUS GAUGE (1u = 140 mm)};
    \node[anchor=west, font=\sffamily\tiny\bfseries, text=primaryDark] at (3, -68) {0 (Pin)};
    \node[anchor=west, font=\sffamily\tiny\bfseries, text=primaryDark] at (3, 0) {0.5u (70)};
    \node[anchor=west, font=\sffamily\tiny\bfseries, text=red!80!black] at (3, 68) {1.0u (140)};
  \end{scope}

  % Footer note
  \node[anchor=south west, font=\sffamily\scriptsize, text=textDark] at (8.5, 2) {
    \textbf{Clearance Rule:} Weapon templates may not overlap each other or cover an invertible drive or other \textit{Self-right} card center. Full Circle ($\varnothing$280mm) \& Large Circle ($r$=280mm) templates are in the A3 PnP PDF.
  };
\end{tikzpicture}

\end{document}
"""


MAT_WEAPON_TEMPLATES_A3_LATEX = r"""\documentclass{article}
\usepackage{amsmath,amssymb}
\usepackage{tikz}
\usepackage{geometry}
\geometry{paperwidth=420mm, paperheight=297mm, margin=0mm}
\pagestyle{empty}
\usetikzlibrary{calc,patterns,arrows.meta}

\definecolor{primaryDark}{HTML}{1A202C}
\definecolor{accentBlue}{HTML}{2B6CB0}
\definecolor{arenaRed}{HTML}{C53030}
\definecolor{amberNote}{HTML}{D69E2E}
\definecolor{boxBorder}{HTML}{CBD5E0}
\definecolor{boxBg}{HTML}{F7FAFC}
\definecolor{textDark}{HTML}{2D3748}

\begin{document}

% ==============================================================================
% A3 PAGE 1: MAT-SCALE CIRCLE WEAPON TEMPLATE (r = 1.0u = 140mm, Dia = 280mm)
% ==============================================================================
\noindent
\begin{tikzpicture}[x=1mm, y=1mm]
  \useasboundingbox (0, 0) rectangle (420, 297);

  % Subtle 10mm alignment grid across sheet
  \draw[black!4, step=10] (0, 0) grid (420, 297);

  % Full Circle Template centered at (155, 148.5), radius = 140mm (diameter = 280mm)
  \begin{scope}[shift={(155, 148.5)}]
    % Outer cut guide & clearance disc
    \fill[red!7] (0, 0) circle (140mm);
    % Forward active semicircle tint
    \fill[red!12] (-140, 0) arc (180:0:140mm) -- cycle;
    % Outer circumference (cut line)
    \draw[line width=2.2pt, draw=arenaRed] (0, 0) circle (140mm);
    % Inner 0.5u (70mm) reference ring
    \draw[line width=0.8pt, draw=arenaRed!60, dashed] (0, 0) circle (70mm);
    % Axes & 45-degree radial reference lines
    \draw[line width=0.6pt, draw=primaryDark!45, dashed] (-140, 0) -- (140, 0);
    \draw[line width=0.6pt, draw=primaryDark!45, dashed] (0, -140) -- (0, 140);
    \draw[line width=0.4pt, draw=primaryDark!25, dotted] (-99, -99) -- (99, 99);
    \draw[line width=0.4pt, draw=primaryDark!25, dotted] (-99, 99) -- (99, -99);
    % Forward indicator arrow
    \draw[line width=1.6pt, -{Triangle[length=3.5mm]}, green!60!black] (0, 118) -- (0, 134);
    \node[anchor=south, font=\sffamily\footnotesize\bfseries, text=green!60!black] at (0, 108) {FRONT / ACTIVE ARC};
    % Center pin crosshair (align to weapon card center)
    \draw[line width=1.2pt, primaryDark] (-10, 0) -- (10, 0) (0, -10) -- (0, 10);
    \draw[line width=1.0pt, primaryDark] (0, 0) circle (4mm);
    \fill[primaryDark] (0, 0) circle (1.5mm);
    % Card footprint outline (44x64mm dashed) centered at (0,0) for instant alignment!
    \draw[line width=0.9pt, draw=accentBlue, dashed] (-22, -32) rectangle (22, 32);
    \node[anchor=north, font=\sffamily\scriptsize\bfseries, text=accentBlue] at (0, -34) {44 $\times$ 64 mm Card Alignment Guide};
    % Radius labels
    \node[anchor=south west, font=\sffamily\footnotesize\bfseries, text=arenaRed] at (72, 2) {0.5u (70 mm)};
    \node[anchor=south east, font=\sffamily\footnotesize\bfseries, text=arenaRed] at (137, 2) {1.0u (140 mm)};
    \node[anchor=center, font=\sffamily\large\bfseries, text=primaryDark] at (0, -88) {CIRCLE TEMPLATE};
    \node[anchor=center, font=\sffamily\small, text=textDark] at (0, -96) {Mat Scale: $r = 1.0\text{u} = 140\text{ mm}$ ($\varnothing\,280\text{ mm}$)};
  \end{scope}

  % Right-hand Info & Scale Bar Panel
  \node[anchor=north west, fill=white, draw=boxBorder, rounded corners=3mm, inner sep=5mm, line width=0.9pt] at (306, 286) {
    \begin{minipage}{96mm}
      \sffamily
      {\Large\bfseries\color{primaryDark} MAT-SCALE WEAPON TEMPLATE}\par\vspace{1.5mm}
      {\large\bfseries\color{arenaRed} Circle ($\varnothing\,280\text{ mm}$ / $r = 1\text{ Tile}$)}\par\vspace{4mm}
      {\small\color{textDark}
        \textbf{How to Use on Chassis Mats:}\par\vspace{1.5mm}
        1. Print at \textbf{100\% True Scale} on A3 landscape.\par\vspace{1mm}
        2. Cut out along the solid red outer circle (or print onto clear transparency film).\par\vspace{1mm}
        3. Center the blue dashed box / crosshair directly over your weapon card on the chassis mat.\par\vspace{3mm}
        \textbf{Clearance Checks:}\par\vspace{1mm}
        $\bullet$ Must \textbf{not overlap} any other weapon template.\par\vspace{1mm}
        $\bullet$ Must \textbf{not cover} the center of any \textit{Invertible} drive card or any other \textit{Self-right} card.\par\vspace{3mm}
        \textbf{Scale Reference:}\par\vspace{1mm}
        1 Arena Board Unit (1 Tile) = \textbf{140 mm} on all chassis mats (Square, Triangle, and Wide).
      }
    \end{minipage}
  };

  % 100mm & 50mm Scale Bar (bottom right)
  \begin{scope}[shift={(310, 32)}]
    \draw[line width=1.8pt, primaryDark] (0, 0) -- (100, 0);
    \foreach \sx in {0, 50, 100} {
      \draw[line width=1.1pt, primaryDark] (\sx, -3) -- (\sx, 3);
    }
    \node[anchor=north, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (0, -4) {0};
    \node[anchor=north, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (50, -4) {50 mm};
    \node[anchor=north, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (100, -4) {100 mm};
    \node[anchor=south, font=\sffamily\footnotesize\bfseries, text=primaryDark] at (50, 4) {100 mm TRUE SCALE VERIFICATION BAR};
  \end{scope}
\end{tikzpicture}
\newpage

% ==============================================================================
% A3 PAGE 2: MAT-SCALE LARGE CIRCLE WEAPON TEMPLATE (r = 2.0u = 280mm, 90-deg Sweep)
% ==============================================================================
\noindent
\begin{tikzpicture}[x=1mm, y=1mm]
  \useasboundingbox (0, 0) rectangle (420, 297);

  % Subtle 10mm alignment grid
  \draw[black!4, step=10] (0, 0) grid (420, 297);

  % 90-degree Quadrant of Large Circle (r = 2.0u = 280mm), center at (22, 10)
  \begin{scope}[shift={(22, 10)}]
    % Optional glue/tape registration tabs along the two straight edges
    \fill[gray!10] (-10, 15) -- (0, 22) -- (0, 265) -- (-10, 258) -- cycle;
    \draw[line width=0.6pt, gray!65, dashed] (-10, 15) -- (0, 22) (0, 265) -- (-10, 258) -- (-10, 15);
    \node[rotate=90, font=\sffamily\tiny, text=gray!80!black] at (-5, 140) {OPTIONAL TAPE TAB (TO JOIN 4 QUADRANTS)};

    % Quadrant fill
    \fill[red!8] (0, 0) -- (280, 0) arc (0:90:280mm) -- cycle;
    % Inner 1.0u (140mm) Circle reference sector
    \fill[red!6] (0, 0) -- (140, 0) arc (0:90:140mm) -- cycle;

    % Concentric reference arcs: 0.5u (70mm), 1.0u (140mm), 1.5u (210mm), 2.0u (280mm)
    \draw[line width=0.6pt, draw=arenaRed!45, dotted] (70, 0) arc (0:90:70mm);
    \draw[line width=1.1pt, draw=arenaRed!75, dashed] (140, 0) arc (0:90:140mm);
    \draw[line width=0.6pt, draw=arenaRed!45, dotted] (210, 0) arc (0:90:210mm);

    % 45-degree radial guide line
    \draw[line width=0.6pt, draw=primaryDark!35, dashed] (0, 0) -- (198, 198);

    % Main cut border of quadrant (280mm radius)
    \draw[line width=2.2pt, draw=arenaRed] (0, 0) -- (280, 0) arc (0:90:280mm) -- cycle;

    % Tick marks along bottom & left edges
    \foreach \r/\lbl in {70/0.5u (70), 140/1.0u (140), 210/1.5u (210)} {
      \draw[line width=1.0pt, primaryDark] (\r, 0) -- (\r, 4);
      \node[anchor=south, font=\sffamily\tiny\bfseries, text=primaryDark] at (\r, 4.5) {\lbl};
      \draw[line width=1.0pt, primaryDark] (0, \r) -- (4, \r);
      \node[anchor=west, font=\sffamily\tiny\bfseries, text=primaryDark] at (5, \r) {\lbl};
    }
    \node[anchor=south east, font=\sffamily\tiny\bfseries, text=arenaRed] at (277, 4.5) {2.0u (280)};
    \node[anchor=north west, font=\sffamily\tiny\bfseries, text=arenaRed] at (5, 277) {2.0u (280)};

    % Center Pivot Pin at (0,0)
    \draw[line width=1.2pt, primaryDark] (0, 0) circle (4mm);
    \fill[primaryDark] (0, 0) circle (1.6mm);
    \fill[white] (0, 0) circle (0.6mm);
    \node[anchor=south west, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (6, 12) {PIVOT CENTER (WEAPON CARD CENTER)};

    % Arc labels
    \node[rotate=-45, font=\sffamily\footnotesize\bfseries, text=arenaRed] at (104, 104) {1.0u Circle ($r = 140\text{ mm}$)};
    \node[rotate=-45, font=\sffamily\large\bfseries, text=arenaRed] at (190, 190) {LARGE CIRCLE ($r = 2.0\text{u} = 280\text{ mm}$)};
  \end{scope}

  % Right-hand Info & Scale Bar Panel
  \node[anchor=north west, fill=white, draw=boxBorder, rounded corners=3mm, inner sep=5mm, line width=0.9pt] at (310, 286) {
    \begin{minipage}{94mm}
      \sffamily
      {\Large\bfseries\color{primaryDark} MAT-SCALE WEAPON TEMPLATE}\par\vspace{1.5mm}
      {\large\bfseries\color{arenaRed} Large Circle ($r = 2\text{ Tiles} = 280\text{ mm}$)}\par\vspace{4mm}
      {\small\color{textDark}
        \textbf{Option A --- Single-Sheet 360$^\circ$ Sweep:}\par\vspace{1mm}
        Cut out this 90$^\circ$ quadrant, place the corner pivot dot on the weapon card's center, and rotate it around the center to check all 4 quadrants.\par\vspace{3mm}
        \textbf{Option B --- Full $\varnothing\,560\text{ mm}$ Disc:}\par\vspace{1mm}
        Print 4 copies of this page and tape/glue the quadrants together using the optional registration tabs.\par\vspace{3mm}
        \textbf{Bonus:} The dashed inner arc at \textbf{140 mm (1.0u)} also checks standard Circle templates, and the ruled edges measure 0.5u, 1.0u, 1.5u, and 2.0u directly on your mat.
      }
    \end{minipage}
  };

  % 100mm Scale Bar (bottom right)
  \begin{scope}[shift={(312, 32)}]
    \draw[line width=1.8pt, primaryDark] (0, 0) -- (100, 0);
    \foreach \sx in {0, 50, 100} {
      \draw[line width=1.1pt, primaryDark] (\sx, -3) -- (\sx, 3);
    }
    \node[anchor=north, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (0, -4) {0};
    \node[anchor=north, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (50, -4) {50 mm};
    \node[anchor=north, font=\sffamily\scriptsize\bfseries, text=primaryDark] at (100, -4) {100 mm};
    \node[anchor=south, font=\sffamily\footnotesize\bfseries, text=primaryDark] at (50, 4) {100 mm TRUE SCALE VERIFICATION BAR};
  \end{scope}
\end{tikzpicture}

\end{document}
"""


def check_tool(tool_name: str) -> None:
    if shutil.which(tool_name) is None:
        sys.exit(f"Error: required tool '{tool_name}' is not installed or not in PATH.")


def build_cards_sheet(force: bool = False) -> Path:
    """Builds cardCreation/build/print_sheet_a4.pdf if missing or forced."""
    output_pdf = CARD_BUILD_DIR / "print_sheet_a4.pdf"
    if output_pdf.is_file() and not force:
        return output_pdf

    print("Building A4 card print sheets (56x87mm cards with 2.5mm bleed)...")
    cmd = [
        sys.executable,
        str(REPO_ROOT / "cardCreation" / "generateCards.py"),
    ]
    res = subprocess.run(cmd, cwd=REPO_ROOT / "cardCreation")
    if res.returncode != 0:
        sys.exit(f"Error running generateCards.py (exit code {res.returncode})")

    tex_file = CARD_BUILD_DIR / "print_sheet_a4.tex"
    if not tex_file.is_file():
        # Fall back to generate_card_sheet.py
        cmd = [
            sys.executable,
            str(REPO_ROOT / "cardCreation" / "generate_card_sheet.py"),
            "--csv", str(CARD_BUILD_DIR / "all_cards.csv"),
            "--output", str(tex_file),
            "--cols", "4",
            "--rows", "2",
            "--a4",
        ]
        res = subprocess.run(cmd, cwd=REPO_ROOT / "cardCreation")
        if res.returncode != 0:
            sys.exit("Error generating print_sheet_a4.tex")

    cmd = ["pdflatex", "-interaction=nonstopmode", tex_file.name]
    res = subprocess.run(cmd, cwd=CARD_BUILD_DIR, stdout=subprocess.DEVNULL)
    if res.returncode != 0 or not output_pdf.is_file():
        sys.exit("Error compiling print_sheet_a4.tex to PDF")

    return output_pdf


def build_movement_templates_if_missing() -> None:
    """Ensures movement template PNGs exist."""
    required = ["straight.png", "spin.png", "pivot.png", "curve_gentle.png", "curve_medium.png", "curve_sharp.png"]
    missing = [f for f in required if not (TEMPLATES_DIR / f).is_file()]
    if missing:
        print(f"Missing movement templates ({missing}), generating...")
        cmd = [sys.executable, str(REPO_ROOT / "generate_movement_templates.py")]
        res = subprocess.run(cmd, cwd=REPO_ROOT)
        if res.returncode != 0:
            sys.exit("Error generating movement templates.")


def build_action_cards_sheet(force: bool = False) -> Path:
    """Builds cardCreation/build/action_cards_pnp_a4.pdf (2 full sets of 18 action cards = 36 cards)."""
    output_pdf = CARD_BUILD_DIR / "action_cards_pnp_a4.pdf"
    if output_pdf.is_file() and not force:
        return output_pdf

    print("Building Action Cards A4 sheets (2 decks: 36 cards total)...")
    cmd = [
        sys.executable,
        str(REPO_ROOT / "cardCreation" / "generate_action_cards.py"),
    ]
    res = subprocess.run(cmd, cwd=REPO_ROOT / "cardCreation")
    if res.returncode != 0:
        sys.exit(f"Error running generate_action_cards.py (exit code {res.returncode})")

    # Read base action cards list and duplicate for Player 1 & Player 2 (36 cards total)
    base_csv = CARD_BUILD_DIR / "action_cards.csv"
    with open(base_csv, "r", encoding="utf-8") as f:
        cards = [line.strip() for line in f if line.strip()]

    pnp_cards = cards * 2  # 2 full decks
    pnp_csv = CARD_BUILD_DIR / "action_cards_pnp_list.csv"
    with open(pnp_csv, "w", encoding="utf-8") as f:
        for c in pnp_cards:
            f.write(f"{c}\n")

    tex_file = CARD_BUILD_DIR / "action_cards_pnp_a4.tex"
    cmd = [
        sys.executable,
        str(REPO_ROOT / "cardCreation" / "generate_card_sheet.py"),
        "--csv", str(pnp_csv),
        "--output", str(tex_file),
        "--cols", "4",
        "--rows", "2",
        "--a4",
    ]
    res = subprocess.run(cmd, cwd=REPO_ROOT / "cardCreation")
    if res.returncode != 0:
        sys.exit("Error generating action_cards_pnp_a4.tex")

    cmd = ["pdflatex", "-interaction=nonstopmode", tex_file.name]
    res = subprocess.run(cmd, cwd=CARD_BUILD_DIR, stdout=subprocess.DEVNULL)
    if res.returncode != 0 or not output_pdf.is_file():
        sys.exit("Error compiling action_cards_pnp_a4.tex to PDF")

    return output_pdf


def build_a4_pnp_pdf(output_path: Path, force_cards: bool = False) -> Path:
    """Compiles and merges all cards and templates into A4 PnP PDF."""
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    cards_pdf = build_cards_sheet(force=force_cards)
    action_cards_pdf = build_action_cards_sheet(force=force_cards)
    build_movement_templates_if_missing()

    # Write and compile template pages (Pages 12-15)
    tpl_tex = BUILD_DIR / "pnp_templates_a4.tex"
    with open(tpl_tex, "w", encoding="utf-8") as fh:
        fh.write(TEMPLATES_LATEX_SOURCE)

    print("Compiling movement & weapon templates, miniatures, and tokens...")
    cmd = [
        "pdflatex",
        "-interaction=nonstopmode",
        f"-output-directory={BUILD_DIR}",
        str(tpl_tex),
    ]
    res = subprocess.run(cmd, cwd=REPO_ROOT, stdout=subprocess.DEVNULL)
    tpl_pdf = BUILD_DIR / "pnp_templates_a4.pdf"
    if res.returncode != 0 or not tpl_pdf.is_file():
        sys.exit("Error compiling pnp_templates_a4.tex to PDF")

    print(f"Merging components ({cards_pdf.name}), action cards ({action_cards_pdf.name}), and templates ({tpl_pdf.name}) into {output_path.name}...")
    cmd = [
        "qpdf",
        "--empty",
        "--pages",
        str(cards_pdf),
        str(action_cards_pdf),
        str(tpl_pdf),
        "--",
        str(output_path),
    ]
    res = subprocess.run(cmd, cwd=REPO_ROOT)
    if res.returncode != 0 or not output_path.is_file():
        sys.exit(f"Error merging A4 PnP PDF via qpdf (exit code {res.returncode})")

    return output_path


def build_a3_pnp_pdf(output_path: Path) -> Path:
    """Merges chassis mats, automata sheets, and A3 mat-scale circular weapon templates into the A3/Half-A2 PnP PDF."""
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    # Ensure chassis sheets exist
    chassis_files = [
        CHASSIS_DIR / "viper_wedge_chassis_sheet.pdf",
        CHASSIS_DIR / "nautiloid_drum_chassis_sheet.pdf",
        CHASSIS_DIR / "ssp_20_billet_chassis_sheet.pdf",
    ]
    if any(not f.is_file() for f in chassis_files):
        print("Chassis sheets missing, generating...")
        cmd = [sys.executable, str(REPO_ROOT / "scripts" / "generate_chassis_sheets.py")]
        res = subprocess.run(cmd, cwd=REPO_ROOT)
        if res.returncode != 0:
            sys.exit("Error generating chassis sheets.")

    automata_pdf = AUTOMATA_DIR / "automata_sheets.pdf"
    if not automata_pdf.is_file():
        sys.exit(f"Error: Automata sheets not found at {automata_pdf}")

    # Compile A3 mat-scale circular weapon templates (Circle Ø280mm & Large Circle r=280mm quadrant)
    mat_tpl_tex = BUILD_DIR / "pnp_mat_weapon_templates_a3.tex"
    with open(mat_tpl_tex, "w", encoding="utf-8") as fh:
        fh.write(MAT_WEAPON_TEMPLATES_A3_LATEX)

    print("Compiling A3 mat-scale circular weapon clearance templates (Circle & Large Circle)...")
    cmd = [
        "pdflatex",
        "-interaction=nonstopmode",
        f"-output-directory={BUILD_DIR}",
        str(mat_tpl_tex),
    ]
    res = subprocess.run(cmd, cwd=REPO_ROOT, stdout=subprocess.DEVNULL)
    mat_tpl_pdf = BUILD_DIR / "pnp_mat_weapon_templates_a3.pdf"
    if res.returncode != 0 or not mat_tpl_pdf.is_file():
        sys.exit("Error compiling pnp_mat_weapon_templates_a3.tex to PDF")

    print(f"Merging 3 chassis mats, automata sheets, and 2 mat-scale circular weapon templates into {output_path.name}...")
    cmd = [
        "qpdf",
        "--empty",
        "--pages",
        *[str(f) for f in chassis_files],
        str(automata_pdf),
        str(mat_tpl_pdf),
        "--",
        str(output_path),
    ]
    res = subprocess.run(cmd, cwd=REPO_ROOT)
    if res.returncode != 0 or not output_path.is_file():
        sys.exit(f"Error merging A3 PnP PDF via qpdf (exit code {res.returncode})")

    return output_path


def get_pdf_info(pdf_path: Path) -> dict:
    """Extract page count and file size."""
    size_mb = pdf_path.stat().st_size / (1024 * 1024)
    pages = "?"
    try:
        out = subprocess.check_output(["pdfinfo", str(pdf_path)], text=True)
        for line in out.splitlines():
            if line.startswith("Pages:"):
                pages = line.split(":", 1)[1].strip()
    except Exception:
        pass
    return {"size_mb": size_mb, "pages": pages}


def main():
    parser = argparse.ArgumentParser(
        description="Generate Print and Play PDFs for Robot Battles (A4 Cards & Templates, A3 Chassis & Automata)."
    )
    parser.add_argument(
        "--output-a4",
        type=Path,
        default=BUILD_DIR / "robot_battles_pnp_a4.pdf",
        help="Target path for A4 Print and Play PDF (default: build/robot_battles_pnp_a4.pdf)",
    )
    parser.add_argument(
        "--output-a3",
        type=Path,
        default=BUILD_DIR / "robot_battles_pnp_a3.pdf",
        help="Target path for A3 Print and Play PDF (default: build/robot_battles_pnp_a3.pdf)",
    )
    parser.add_argument(
        "--force-rebuild-cards",
        action="store_true",
        help="Force re-generation and compilation of all 44 card TikZ files",
    )
    args = parser.parse_args()

    check_tool("pdflatex")
    check_tool("qpdf")

    start_time = time.perf_counter()
    print("=" * 80)
    print(" GENERATING PRINT AND PLAY (PnP) PDF PACKAGES")
    print(f" Repository: {REPO_ROOT}")
    print("=" * 80)

    # 1. Build A4 PnP PDF
    a4_pdf = build_a4_pnp_pdf(args.output_a4, force_cards=args.force_rebuild_cards)
    a4_info = get_pdf_info(a4_pdf)

    # 2. Build A3 PnP PDF
    a3_pdf = build_a3_pnp_pdf(args.output_a3)
    a3_info = get_pdf_info(a3_pdf)

    elapsed = time.perf_counter() - start_time
    print("\n" + "=" * 80)
    print(" ✔ PRINT AND PLAY GENERATION COMPLETE")
    print(f" A4 Package: {a4_pdf} ({a4_info['pages']} pages, {a4_info['size_mb']:.2f} MB)")
    print(f" A3 Package: {a3_pdf} ({a3_info['pages']} pages, {a3_info['size_mb']:.2f} MB)")
    print(f" Total time: {elapsed:.2f}s")
    print("=" * 80)


if __name__ == "__main__":
    main()
