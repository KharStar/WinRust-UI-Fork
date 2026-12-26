//! DoodlebookOS style helpers for the main bar: soft Material group pills and adaptive top-bar ink.
//!
//! DoodlebookOS puts its status cluster and clock in soft pills (PillButtonBg #dedfe6 light, #23252d dark) and picks
//! their ink from the wallpaper's top-bar luminance (extras/scripts/doodlebookos-topbar-color). Both helpers keep the
//! other styles' drawing unchanged, so the bar's main paint routine only swaps one call per site.
use super::*;

/// The system group's pill: always present in the Doodlebook styles (Material pill colour, deepening on hover and
/// taking a hint of the accent while pressed); other styles keep the hover-only translucent pill.
pub(super) unsafe fn sys_pill(dc: HDC, grp: RECT, has_grp: bool, tg: f32, pg: f32, rad: i32) {
    if style().is_doodlebook() {
        if has_grp {
            fill(dc, grp, mix(mix(pal().hover, pal().active, tg), pal().accent, 0.45 * pg), rad);
        }
    } else if has_grp && (tg > 0.01 || pg > 0.0) {
        fill(dc, grp, mix(mix(pal().bg, tray::hover::color(), tg), pal().accent, 0.5 * pg), rad);
    }
}

/// The clock's own soft pill: always present in the Doodlebook styles (pill colour, pressed colour while hovered or
/// while its calendar flyout is open); the other styles keep the plain hover glow.
pub(super) unsafe fn clock_pill(dc: HDC, cb: RECT, hot: bool) {
    if style().is_doodlebook() {
        fill(dc, cb, if hot { pal().active } else { pal().hover }, sc(8));
    } else {
        glow(dc, CLOCK, hot, cb, pal().bg, pal().hover, sc(8));
    }
}

/// Adaptive ink for the system group: DoodlebookOS' StatusCluster sits in the right top-bar region.
pub(super) fn sys_ink() -> u32 {
    winrust_common::style::bar_ink(winrust_common::style::Region::Right)
}

/// Adaptive ink for the clock: DoodlebookOS' DateTime sits in the left top-bar region.
pub(super) fn clock_ink() -> u32 {
    winrust_common::style::bar_ink(winrust_common::style::Region::Left)
}

/// Dimmed date line under the clock, keeping the same adaptive choice as the time.
pub(super) fn clock_dim_ink() -> u32 {
    winrust_common::style::bar_dim_ink(winrust_common::style::Region::Left)
}
