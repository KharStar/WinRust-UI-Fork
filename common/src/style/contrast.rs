//! DoodlebookOS adaptive top-bar contrast: wallpaper luminance under the top-bar regions and the ink over it.
//!
//! DoodlebookOS' `doodlebookos-topbar-color` samples the wallpaper behind two top-bar regions (x 0-25 % / 75-100 %,
//! y 0-5 %) and picks black ink over bright wallpaper, white over dark. WinRust reads the desktop's BMP copy
//! (`%LOCALAPPDATA%\rs-shell\wallpaper.bmp`) and keeps a WCAG contrast fallback to the theme's own text colour, so a
//! missing or not yet converted wallpaper, or an ink that would vanish on the bar surface, never hides the bar's text.
use super::{Style, mix, pal, rgb, style};
use std::path::PathBuf;
use std::sync::Mutex;
use std::time::SystemTime;

/// Which top-bar region of DoodlebookOS: the DateTime side (left) or the StatusCluster side (right).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Region { Left, Right }

/// Brightness above which DoodlebookOS paints black ink over the wallpaper (0.55 on the 0..1 luma scale).
const THRESHOLD: f32 = 0.55;
/// Minimum WCAG contrast ratio of the adaptive ink against the surface it is painted on.
const MIN_CONTRAST: f32 = 3.0;
const BLACK: u32 = rgb(0, 0, 0);
const WHITE: u32 = rgb(255, 255, 255);

/// DoodlebookOS luma of 8-bit sRGB channels: `(0.299 r + 0.587 g + 0.114 b) / 255`.
fn luma(r: u8, g: u8, b: u8) -> f32 {
    (0.299 * r as f32 + 0.587 * g as f32 + 0.114 * b as f32) / 255.0
}

fn lin(c: u8) -> f32 {
    let s = c as f32 / 255.0;
    if s <= 0.03928 { s / 12.92 } else { ((s + 0.055) / 1.055).powf(2.4) }
}

/// WCAG 2.x relative luminance of a COLORREF.
fn rel_luminance(c: u32) -> f32 {
    0.2126 * lin((c & 255) as u8) + 0.7152 * lin(((c >> 8) & 255) as u8) + 0.0722 * lin(((c >> 16) & 255) as u8)
}

/// WCAG 2.x contrast ratio between two COLORREF colours (1..21).
pub fn contrast(a: u32, b: u32) -> f32 {
    let (x, y) = (rel_luminance(a), rel_luminance(b));
    (x.max(y) + 0.05) / (x.min(y) + 0.05)
}

/// The ink DoodlebookOS picks for wallpaper luma `lum`: black over bright, white over dark.
fn ink_for(lum: f32) -> u32 {
    if lum > THRESHOLD { BLACK } else { WHITE }
}

/// Ink for wallpaper luma `lum` painted on `surface`: the DoodlebookOS ink when it keeps [`MIN_CONTRAST`] against
/// the surface, else the theme's own text colour `fallback`.
pub fn ink_or_fallback(lum: f32, surface: u32, fallback: u32) -> u32 {
    let ink = ink_for(lum);
    if contrast(ink, surface) >= MIN_CONTRAST { ink } else { fallback }
}

/// Reads the top-bar regions of an uncompressed 24/32-bit BMP (`BI_RGB`). None for any other format.
fn bmp_region_lumas(data: &[u8]) -> Option<[f32; 2]> {
    if data.len() < 54 || &data[0..2] != b"BM" { return None; }
    let u32_at = |o: usize| -> Option<u32> { Some(u32::from_le_bytes(data.get(o..o + 4)?.try_into().ok()?)) };
    let i32_at = |o: usize| -> Option<i32> { Some(i32::from_le_bytes(data.get(o..o + 4)?.try_into().ok()?)) };
    let u16_at = |o: usize| -> Option<u16> { Some(u16::from_le_bytes(data.get(o..o + 2)?.try_into().ok()?)) };
    let (off, w, hh, bpp, comp) = (u32_at(10)? as usize, i32_at(18)?, i32_at(22)?, u16_at(28)?, u32_at(30)?);
    if comp != 0 || (bpp != 24 && bpp != 32) || w <= 0 || hh == 0 { return None; }
    let (w, h, top_down) = (w as usize, hh.unsigned_abs() as usize, hh < 0);
    let px = bpp as usize / 8;
    let stride = (w * px + 3) & !3;
    if off.checked_add(stride.checked_mul(h)?)? > data.len() { return None; }
    // only the top 5 % of rows (bottom-up BMPs store them last)
    let rh = ((h as f32 * 0.05).ceil() as usize).max(1).min(h);
    let (mut sum, mut n) = ([0.0f64; 2], [0usize; 2]);
    for y in 0..rh {
        let row = off + (if top_down { y } else { h - 1 - y }) * stride;
        for x in 0..w {
            let region = if x < w / 4 { 0 } else if x >= w * 3 / 4 { 1 } else { continue };
            let p = row + x * px;
            sum[region] += luma(data[p + 2], data[p + 1], data[p]) as f64;
            n[region] += 1;
        }
    }
    if n[0] == 0 || n[1] == 0 { return None; }
    Some([(sum[0] / n[0] as f64) as f32, (sum[1] / n[1] as f64) as f32])
}

fn wallpaper_path() -> Option<PathBuf> {
    std::env::var_os("LOCALAPPDATA").map(|b| PathBuf::from(b).join("rs-shell").join("wallpaper.bmp"))
}

fn read_lumas() -> Option<[f32; 2]> {
    #[derive(PartialEq)]
    struct Stamp { len: u64, modified: Option<SystemTime> }
    let path = wallpaper_path()?;
    let meta = std::fs::metadata(&path).ok()?;
    let stamp = Stamp { len: meta.len(), modified: meta.modified().ok() };
    static CACHE: Mutex<Option<(Stamp, Option<[f32; 2]>)>> = Mutex::new(None);
    let mut cache = CACHE.lock().unwrap_or_else(|e| e.into_inner());
    if let Some((s, lumas)) = cache.as_ref() {
        if *s == stamp { return *lumas; }
    }
    let lumas = std::fs::read(&path).ok().and_then(|d| bmp_region_lumas(&d));
    *cache = Some((stamp, lumas));
    lumas
}

/// Wallpaper luma under a DoodlebookOS top-bar region; None when no readable wallpaper bitmap is there.
pub fn wallpaper_luma(region: Region) -> Option<f32> {
    read_lumas().map(|l| l[region as usize])
}

/// Adaptive ink for a DoodlebookOS top-bar region, with `fallback` (the theme's text colour) when the wallpaper is
/// missing or the adaptive ink lacks contrast on `surface`.
pub fn topbar_ink(region: Region, surface: u32, fallback: u32) -> u32 {
    wallpaper_luma(region).map_or(fallback, |lum| ink_or_fallback(lum, surface, fallback))
}

/// Ink for the bar's own system and clock texts: the Doodlebook styles use the adaptive ink over the theme surface;
/// every other style keeps the theme's text colour.
pub fn bar_ink(region: Region) -> u32 {
    let p = pal();
    if matches!(style(), Style::DoodlebookLight | Style::DoodlebookDark) { topbar_ink(region, p.bg, p.text) } else { p.text }
}

/// Dimmed second line for the clock, built on [`bar_ink`].
pub fn bar_dim_ink(region: Region) -> u32 {
    let p = pal();
    if matches!(style(), Style::DoodlebookLight | Style::DoodlebookDark) { mix(p.dim, topbar_ink(region, p.bg, p.text), 0.35) } else { mix(p.dim, p.text, 0.35) }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Builds an uncompressed BMP `w`x`h` filled by `px(x, y)` (row 0 = top), 24 or 32 bpp, top-down or bottom-up.
    fn bmp(w: usize, h: usize, bpp: u16, top_down: bool, px: impl Fn(usize, usize) -> u32) -> Vec<u8> {
        let bytes = bpp as usize / 8;
        let stride = (w * bytes + 3) & !3;
        let off = 54usize;
        let mut d = vec![0u8; off + stride * h];
        d[0..2].copy_from_slice(b"BM");
        d[10..14].copy_from_slice(&(off as u32).to_le_bytes());
        d[18..22].copy_from_slice(&(w as i32).to_le_bytes());
        d[22..26].copy_from_slice(&(if top_down { -(h as i32) } else { h as i32 }).to_le_bytes());
        d[28..30].copy_from_slice(&bpp.to_le_bytes());
        for y in 0..h {
            let row = off + if top_down { y } else { h - 1 - y } * stride;
            for x in 0..w {
                let p = px(x, y);
                let o = row + x * bytes;
                d[o] = p as u8;
                d[o + 1] = (p >> 8) as u8;
                d[o + 2] = (p >> 16) as u8;
                if bytes == 4 { d[o + 3] = 255; }
            }
        }
        d
    }

    #[test]
    fn luma_threshold_follows_doodlebookos_050() {
        assert!(luma(0, 0, 0).abs() < 1e-6);
        assert!((luma(255, 255, 255) - 1.0).abs() < 1e-6);
        assert_eq!(ink_for(0.56), BLACK);
        assert_eq!(ink_for(0.55), WHITE);
        assert_eq!(ink_for(0.10), WHITE);
    }

    #[test]
    fn adaptive_ink_falls_back_when_it_lacks_contrast_on_the_surface() {
        let (light_bg, dark_bg) = (rgb(244, 243, 247), rgb(45, 48, 67));
        // bright wallpaper: black ink is readable on a light surface, but not on a dark one
        assert_eq!(ink_or_fallback(0.8, light_bg, rgb(27, 27, 31)), BLACK);
        assert_eq!(ink_or_fallback(0.8, dark_bg, rgb(230, 229, 241)), rgb(230, 229, 241));
        // dark wallpaper: white ink is readable on the dark surface, not on the light one
        assert_eq!(ink_or_fallback(0.2, dark_bg, rgb(230, 229, 241)), WHITE);
        assert_eq!(ink_or_fallback(0.2, light_bg, rgb(27, 27, 31)), rgb(27, 27, 31));
        assert!(contrast(rgb(0, 0, 0), rgb(255, 255, 255)) > 20.9);
    }


    #[test]
    fn bmp_regions_sample_only_the_top_five_percent_left_and_right_quarters() {
        // 40 x 40, left quarter white, right quarter black, middle grey; the bottom half is the opposite colour to
        // prove the sampling stays in the top rows (the middle rows carry the flipped colour too).
        let px = |x: usize, y: usize| -> u32 {
            let top = y < 2;
            match (x < 10, x >= 30) {
                (true, _) => if top { 0x00FF_FFFF } else { 0x0000_0000 },
                (_, true) => if top { 0x0000_0000 } else { 0x00FF_FFFF },
                _ => 0x0080_8080,
            }
        };
        for (bpp, top_down) in [(24u16, false), (24, true), (32, false), (32, true)] {
            let [l, r] = bmp_region_lumas(&bmp(40, 40, bpp, top_down, px)).unwrap();
            assert!((l - 1.0).abs() < 1e-5, "left {l} bpp={bpp} top_down={top_down}");
            assert!(r < 1e-5, "right {r} bpp={bpp} top_down={top_down}");
        }
        assert!(bmp_region_lumas(b"not a bmp").is_none());
        let mut bad = bmp(40, 40, 24, false, px);
        bad[30..34].copy_from_slice(&1u32.to_le_bytes()); // BI_RLE8, unsupported
        assert!(bmp_region_lumas(&bad).is_none());
        assert!(bmp_region_lumas(&bad[..60]).is_none());
    }
}
