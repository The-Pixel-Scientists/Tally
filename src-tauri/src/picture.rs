// SPDX-License-Identifier: AGPL-3.0-or-later
//! Chart pictures (#90): the chart's SVG, drawn to PNG by resvg in the
//! shell, so a picture has the same pixels on every system rather than
//! whatever each web view's canvas makes of it.
//!
//! The SVG comes from the page. It may hold `data:` images but never loads
//! a file or a URL, and its size and the picture's are both capped.

use std::sync::{Arc, LazyLock};

use base64::Engine;
use resvg::tiny_skia::{Pixmap, Transform};
use resvg::usvg::{self, FontdbResolver, ImageHrefResolver, Options, Resolvers};

/// Largest SVG accepted, in bytes.
const MAX_SVG: usize = 16 * 1024 * 1024;
/// Largest picture, in pixels (about 8000 by 8000).
const MAX_PIXELS: u64 = 64_000_000;

/// The system's fonts, loaded once, the first time a picture has text.
static FONTS: LazyLock<Arc<FontdbResolver>> = LazyLock::new(|| Arc::new(FontdbResolver::system()));

/// Draws `svg` at `scale` times its size and returns the PNG's bytes.
pub fn render(svg: &str, scale: f32) -> Result<Vec<u8>, String> {
    if svg.len() > MAX_SVG {
        return Err("That chart is too large to make a picture of.".into());
    }
    if !(scale.is_finite() && scale > 0.0 && scale <= 8.0) {
        return Err("The picture's scale must be between 0 and 8.".into());
    }
    let options = Options {
        resources_dir: None,
        // Text with no font family a system has falls back to sans-serif.
        font_family: "sans-serif".into(),
        ..Options::default()
    };
    let fonts = FONTS.clone();
    let resolvers = Resolvers {
        image_href: ImageHrefResolver {
            resolve_data: ImageHrefResolver::default_data_resolver(),
            // No files and no URLs: only images inside the SVG itself.
            resolve_string: Box::new(|_, _, _| None),
        },
        font: &*fonts,
    };
    let tree = usvg::Tree::from_str(svg, &options, &resolvers)
        .map_err(|e| format!("The chart could not be read: {e}"))?;
    let size = tree.size();
    let width = (size.width() * scale).ceil() as u64;
    let height = (size.height() * scale).ceil() as u64;
    if width == 0 || height == 0 || width * height > MAX_PIXELS {
        return Err("That picture would be too large.".into());
    }
    let mut pixmap = Pixmap::new(width as u32, height as u32)
        .ok_or("There is not enough memory for that picture.")?;
    resvg::render(
        &tree,
        Transform::from_scale(scale, scale),
        &mut pixmap.as_mut(),
    );
    pixmap
        .encode_png()
        .map_err(|e| format!("The picture could not be written: {e}"))
}

/// The SVG `svg` as a PNG at `scale` times its size (2 when left out),
/// returned as base64, ready for `save_picked_file` or an export.
#[tauri::command]
pub async fn svg_to_png(svg: String, scale: Option<f32>) -> Result<String, String> {
    let scale = scale.unwrap_or(2.0);
    let png = tauri::async_runtime::spawn_blocking(move || render(&svg, scale))
        .await
        .map_err(|e| e.to_string())??;
    Ok(base64::engine::general_purpose::STANDARD.encode(png))
}

#[cfg(test)]
mod tests {
    use super::*;

    const CHART: &str = r##"<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50" viewBox="0 0 100 50">
        <rect width="100%" height="100%" fill="#ffffff"/>
        <rect x="10" y="10" width="30" height="40" fill="#2f6fde"/>
        <text x="60" y="30" font-family="system-ui, sans-serif" font-size="12">Chart</text>
    </svg>"##;

    fn pixel(png: &[u8], x: u32, y: u32) -> [u8; 4] {
        let pixmap = Pixmap::decode_png(png).unwrap();
        let p = pixmap.pixel(x, y).unwrap();
        [p.red(), p.green(), p.blue(), p.alpha()]
    }

    #[test]
    fn draws_at_the_scale_asked() {
        let png = render(CHART, 2.0).unwrap();
        let pixmap = Pixmap::decode_png(&png).unwrap();
        assert_eq!((pixmap.width(), pixmap.height()), (200, 100));
        assert_eq!(
            pixel(&png, 40, 60),
            [0x2f, 0x6f, 0xde, 255],
            "inside the bar"
        );
        assert_eq!(pixel(&png, 190, 5), [255, 255, 255, 255], "the white paper");
    }

    #[test]
    fn the_same_svg_gives_the_same_pixels() {
        assert_eq!(render(CHART, 1.0).unwrap(), render(CHART, 1.0).unwrap());
    }

    #[test]
    fn files_and_urls_are_never_loaded() {
        let dir = std::env::temp_dir().join(format!("tally-picture-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let red = dir.join("red.png");
        let mut pixmap = Pixmap::new(4, 4).unwrap();
        pixmap.fill(resvg::tiny_skia::Color::from_rgba8(255, 0, 0, 255));
        pixmap.save_png(&red).unwrap();
        let svg = format!(
            r#"<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="4" height="4"><image width="4" height="4" xlink:href="{}"/></svg>"#,
            red.display()
        );
        let png = render(&svg, 1.0).unwrap();
        assert_eq!(pixel(&png, 1, 1)[3], 0, "the file was not drawn");
        let _ = std::fs::remove_dir_all(dir);
    }

    #[test]
    fn refuses_bad_scales_and_huge_pictures() {
        assert!(render(CHART, 0.0).is_err());
        assert!(render(CHART, f32::NAN).is_err());
        assert!(render(CHART, 9.0).is_err());
        let huge = r#"<svg xmlns="http://www.w3.org/2000/svg" width="20000" height="20000"/>"#;
        assert!(render(huge, 1.0).is_err());
        assert!(render("not an svg", 1.0).is_err());
    }
}
