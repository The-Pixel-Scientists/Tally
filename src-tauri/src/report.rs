// SPDX-License-Identifier: AGPL-3.0-or-later
//! PDF reports (#96): the page sends the report as plain blocks, and the
//! shell lays it out with Typst, as a tagged PDF by default and PDF/UA-1 on
//! request, with Atkinson Hyperlegible embedded, or in a report theme's
//! colours and type with its logo (#335).
//!
//! Nothing in the report is read as Typst markup: the blocks go to
//! report/report.typ as JSON, which places each string as text. The Typst
//! world holds only that template, the report and the bundled fonts, so a
//! report cannot reach a file, a URL or a package.

use serde::{Deserialize, Serialize};

/// Largest report accepted, in bytes of JSON, pictures included.
const MAX_REPORT: usize = 128 * 1024 * 1024;
/// Largest chart SVG, as for chart pictures.
const MAX_SVG: usize = 16 * 1024 * 1024;
/// Most blocks in one report.
const MAX_BLOCKS: usize = 20_000;

/// A report, as the page sends it.
#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Report {
    pub title: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub subtitle: Option<String>,
    /// The language of the text, such as "en" or "cy"; "en" if left out.
    #[serde(default = "english")]
    pub lang: String,
    /// "a4" or "us-letter"; "a4" if left out.
    #[serde(default = "a4")]
    pub paper: String,
    /// A report theme's look; Fairfold's if left out.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub theme: Option<Theme>,
    pub blocks: Vec<Block>,
}

/// What a report theme (#102) gives a PDF: its light colours, as "#rrggbb",
/// its type and its logo. The page has checked that the words can be read
/// on the paper.
#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Theme {
    pub ink: String,
    pub muted: String,
    pub grid: String,
    pub paper: String,
    pub accent: String,
    /// Names of fonts on this computer. One that is not here, or that does
    /// not allow embedding, gives way to Atkinson Hyperlegible: ask
    /// `check_fonts` which.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub body: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub headings: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub logo: Option<Logo>,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Logo {
    pub svg: String,
    pub alt: String,
}

/// Why a font a theme names is not used in a PDF.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum FontProblem {
    /// Not on this computer.
    Missing,
    /// Its licence bits do not allow a part of it to be put in a document.
    Locked,
}

fn english() -> String {
    "en".into()
}

fn a4() -> String {
    "a4".into()
}

/// One part of a report, in reading order.
#[derive(Debug, Deserialize, Serialize)]
#[serde(tag = "kind", rename_all = "lowercase", deny_unknown_fields)]
pub enum Block {
    /// A heading, level 1 to 3.
    Heading {
        text: String,
        level: u8,
    },
    Paragraph {
        text: String,
    },
    /// Small italic words, such as when a result was worked out.
    Note {
        text: String,
    },
    /// Text set in Atkinson Hyperlegible Mono, line breaks kept, such as a
    /// formula or a line of a script.
    Code {
        text: String,
    },
    /// A table of text. `align` gives "start" or "end" for each column; if
    /// left out, the first column is to the start and the rest to the end.
    Table {
        #[serde(default, skip_serializing_if = "Option::is_none")]
        caption: Option<String>,
        columns: Vec<String>,
        rows: Vec<Vec<String>>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        align: Option<Vec<String>>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        note: Option<String>,
        /// Headings over the columns of figures, such as the question a
        /// crosstab's columns come from: a banner has one for each question.
        #[serde(default, skip_serializing_if = "Vec::is_empty")]
        over: Vec<Over>,
        /// The places of rows that are a name for the rows under them, such as
        /// the question a part of the table is about: it goes right across.
        #[serde(default, skip_serializing_if = "Vec::is_empty")]
        sections: Vec<usize>,
    },
    /// A chart as SVG, with the description a screen reader gives for it.
    Chart {
        svg: String,
        description: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        caption: Option<String>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        source: Option<String>,
        /// Which chart this is ("<result id>/<block>"), as the engine's
        /// "blocks" export names it; not shown.
        #[serde(default, skip_serializing_if = "Option::is_none")]
        key: Option<String>,
    },
}

/// A heading over some of a table's columns: from the first of them, counted
/// from 0, to the one after the last.
#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Over {
    pub text: String,
    pub from: usize,
    pub to: usize,
}

/// Which PDF to make.
#[derive(Clone, Copy, Debug, Default, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "kebab-case")]
pub enum Standard {
    /// Tagged PDF, which Typst makes by default.
    #[default]
    Tagged,
    /// PDF/UA-1, checked by Typst as it writes the file.
    Ua1,
}

/// Checks the report before layout, so the person gets a plain reason
/// rather than a Typst error.
pub fn check(report: &Report) -> Result<(), String> {
    if report.title.trim().is_empty() {
        return Err("The report needs a title before it can be a PDF.".into());
    }
    let lang = report.lang.as_str();
    if !(2..=3).contains(&lang.len()) || !lang.bytes().all(|b| b.is_ascii_lowercase()) {
        return Err(format!(
            "\"{lang}\" is not a language code Tally knows, such as \"en\"."
        ));
    }
    if !matches!(report.paper.as_str(), "a4" | "us-letter") {
        return Err("The paper size must be A4 or US Letter.".into());
    }
    if report.blocks.len() > MAX_BLOCKS {
        return Err("That report is longer than Tally can make into one PDF.".into());
    }
    if let Some(theme) = &report.theme {
        for colour in [
            &theme.ink,
            &theme.muted,
            &theme.grid,
            &theme.paper,
            &theme.accent,
        ] {
            let digits = colour.strip_prefix('#').unwrap_or_default();
            if digits.len() != 6 || !digits.bytes().all(|b| b.is_ascii_hexdigit()) {
                return Err(format!(
                    "The theme's colour \"{colour}\" must be written as #rrggbb."
                ));
            }
        }
        if let Some(logo) = &theme.logo {
            if logo.alt.trim().is_empty() {
                return Err("The theme's logo needs alternative text.".into());
            }
            if logo.svg.len() > MAX_SVG {
                return Err("The theme's logo is too large to draw.".into());
            }
        }
    }
    let mut charts = 0;
    for block in &report.blocks {
        match block {
            Block::Heading { level, .. } if !(1..=3).contains(level) => {
                return Err("A heading's level must be 1, 2 or 3.".into());
            }
            Block::Table {
                columns,
                rows,
                align,
                over,
                sections,
                ..
            } => {
                if columns.is_empty() {
                    return Err("A table in the report has no columns.".into());
                }
                // In order and side by side, after the columns that name the rows and up to the last.
                let mut next = over.first().map_or(columns.len(), |o| o.from.max(1));
                if !over
                    .iter()
                    .all(|o| o.from == std::mem::replace(&mut next, o.to) && o.to > o.from)
                    || next != columns.len()
                {
                    return Err(
                        "A table in the report has a heading over columns that it does not have."
                            .into(),
                    );
                }
                if sections.iter().any(|&r| r >= rows.len()) {
                    return Err("A table in the report names a part that it does not have.".into());
                }
                if rows.iter().any(|r| r.len() != columns.len()) {
                    return Err(
                        "A table in the report has rows that do not match its columns.".into(),
                    );
                }
                if let Some(align) = align {
                    if align.len() != columns.len()
                        || align.iter().any(|a| a != "start" && a != "end")
                    {
                        return Err(
                            "A table's alignment must give start or end for each column.".into(),
                        );
                    }
                }
            }
            Block::Chart {
                svg,
                description,
                caption,
                ..
            } => {
                charts += 1;
                if svg.len() > MAX_SVG {
                    return Err("A chart in the report is too large to draw.".into());
                }
                if description.trim().is_empty() {
                    let which = caption
                        .as_deref()
                        .map(str::trim)
                        .filter(|c| !c.is_empty())
                        .map_or_else(
                            || format!("Chart {charts}"),
                            |c| format!("The chart \u{201c}{c}\u{201d}"),
                        );
                    return Err(format!(
                        "{which} has no description, so the PDF was not made. Add one and try again."
                    ));
                }
            }
            _ => {}
        }
    }
    Ok(())
}

#[cfg(feature = "pdf")]
mod layout {
    use std::collections::HashMap;
    use std::sync::LazyLock;

    use typst::diag::{FileError, FileResult};
    use typst::foundations::{Bytes, Datetime, Duration};
    use typst::syntax::{FileId, RootedPath, Source, VirtualPath, VirtualRoot};
    use typst::text::{Font, FontBook};
    use typst::utils::LazyHash;
    use typst::{Library, LibraryExt, World};
    use typst_layout::PagedDocument;
    use typst_pdf::{PdfOptions, PdfStandard, PdfStandards};

    use super::{FontProblem, Standard};

    const TEMPLATE: &str = include_str!("../report/report.typ");

    pub(super) const FONT_FILES: [(&str, &[u8]); 7] = [
        (
            "AtkinsonHyperlegibleNext.ttf",
            include_bytes!("../fonts/AtkinsonHyperlegibleNext.ttf"),
        ),
        (
            "AtkinsonHyperlegibleNext-Italic.ttf",
            include_bytes!("../fonts/AtkinsonHyperlegibleNext-Italic.ttf"),
        ),
        (
            "AtkinsonHyperlegibleMono.ttf",
            include_bytes!("../fonts/AtkinsonHyperlegibleMono.ttf"),
        ),
        (
            "AtkinsonHyperlegibleMono-Italic.ttf",
            include_bytes!("../fonts/AtkinsonHyperlegibleMono-Italic.ttf"),
        ),
        // Fallbacks for what Atkinson lacks: Greek, Cyrillic, arrows, maths.
        ("NotoSans.ttf", include_bytes!("../fonts/NotoSans.ttf")),
        (
            "NotoSans-Italic.ttf",
            include_bytes!("../fonts/NotoSans-Italic.ttf"),
        ),
        (
            "NotoSansMath.ttf",
            include_bytes!("../fonts/NotoSansMath.ttf"),
        ),
    ];

    struct Shared {
        library: LazyHash<Library>,
        book: LazyHash<FontBook>,
        fonts: Vec<Font>,
    }

    /// The library and fonts, made once.
    static SHARED: LazyLock<Shared> = LazyLock::new(|| {
        let fonts: Vec<Font> = FONT_FILES
            .iter()
            .flat_map(|(_, data)| Font::iter(Bytes::new(*data)))
            .collect();
        Shared {
            library: LazyHash::new(Library::builder().build()),
            book: LazyHash::new(FontBook::from_fonts(&fonts)),
            fonts,
        }
    });

    /// The computer's own fonts, by name, read once when a theme first asks.
    static SYSTEM: LazyLock<fontdb::Database> = LazyLock::new(|| {
        let mut fonts = fontdb::Database::new();
        fonts.load_system_fonts();
        fonts
    });

    /// Every face of the font family `name` on this computer, or why it
    /// cannot be used. A font says whether it may be embedded, and in part.
    pub(super) fn installed(name: &str) -> Result<Vec<Font>, FontProblem> {
        let mut files: HashMap<std::path::PathBuf, Bytes> = HashMap::new();
        let mut faces = Vec::new();
        let mut locked = false;
        let wanted = SYSTEM
            .faces()
            .filter(|f| f.families.iter().any(|(n, _)| n.eq_ignore_ascii_case(name)));
        for face in wanted {
            let fontdb::Source::File(path) = &face.source else {
                continue;
            };
            let data = match files.get(path) {
                Some(data) => data.clone(),
                None => {
                    let Ok(read) = std::fs::read(path) else {
                        continue;
                    };
                    let data = Bytes::new(read);
                    files.insert(path.clone(), data.clone());
                    data
                }
            };
            let allowed = ttf_parser::Face::parse(&data, face.index).map(|f| {
                f.permissions() != Some(ttf_parser::Permissions::Restricted)
                    && f.is_subsetting_allowed()
                    && f.is_outline_embedding_allowed()
            });
            let Some(font) = Font::new(data, face.index) else {
                continue;
            };
            if allowed != Ok(true) {
                locked = true;
            } else {
                faces.push(font);
            }
        }
        match (faces.is_empty(), locked) {
            (false, _) => Ok(faces),
            (true, true) => Err(FontProblem::Locked),
            (true, false) => Err(FontProblem::Missing),
        }
    }

    fn id(name: &str) -> FileId {
        FileId::new(RootedPath::new(
            VirtualRoot::Project,
            VirtualPath::new(name).expect("a fixed path"),
        ))
    }

    struct Sheet {
        main: FileId,
        data: FileId,
        report: Bytes,
        today: Option<(i32, u8, u8)>,
        /// A theme's own fonts, after the shipped ones.
        extra: Vec<Font>,
        book: Option<LazyHash<FontBook>>,
    }

    impl Sheet {
        fn new(report_json: Vec<u8>, extra: Vec<Font>) -> Self {
            Sheet {
                main: id("report.typ"),
                data: id("report.json"),
                report: Bytes::new(report_json),
                today: today(),
                book: (!extra.is_empty()).then(|| {
                    LazyHash::new(FontBook::from_fonts(SHARED.fonts.iter().chain(&extra)))
                }),
                extra,
            }
        }
    }

    impl World for Sheet {
        fn library(&self) -> &LazyHash<Library> {
            &SHARED.library
        }
        fn book(&self) -> &LazyHash<FontBook> {
            self.book.as_ref().unwrap_or(&SHARED.book)
        }
        fn main(&self) -> FileId {
            self.main
        }
        fn source(&self, id: FileId) -> FileResult<Source> {
            if id == self.main {
                Ok(Source::new(id, TEMPLATE.into()))
            } else {
                Err(FileError::NotFound(id.vpath().get_without_slash().into()))
            }
        }
        fn file(&self, id: FileId) -> FileResult<Bytes> {
            if id == self.data {
                Ok(self.report.clone())
            } else {
                Err(FileError::NotFound(id.vpath().get_without_slash().into()))
            }
        }
        fn font(&self, index: usize) -> Option<Font> {
            match index.checked_sub(SHARED.fonts.len()) {
                None => SHARED.fonts.get(index).cloned(),
                Some(extra) => self.extra.get(extra).cloned(),
            }
        }
        fn today(&self, _offset: Option<Duration>) -> Option<Datetime> {
            let (y, m, d) = self.today?;
            Datetime::from_ymd(y, m, d)
        }
    }

    fn today() -> Option<(i32, u8, u8)> {
        let now = crate::log::now_utc();
        let mut parts = now.get(..10)?.split('-');
        Some((
            parts.next()?.parse().ok()?,
            parts.next()?.parse().ok()?,
            parts.next()?.parse().ok()?,
        ))
    }

    /// Pieces of text that print over each other, or past the edge of the
    /// page, for tests of tables.
    #[cfg(test)]
    pub(super) fn collisions(report_json: Vec<u8>) -> Vec<String> {
        use typst::layout::{Frame, FrameItem};
        fn walk(frame: &Frame, x: f64, y: f64, out: &mut Vec<(f64, f64, f64, String)>) {
            for (at, item) in frame.items() {
                let (x, y) = (x + at.x.to_pt(), y + at.y.to_pt());
                match item {
                    FrameItem::Text(t) => {
                        out.push((y, x, x + t.width().to_pt(), t.text.to_string()));
                    }
                    FrameItem::Group(group) => walk(&group.frame, x, y, out),
                    _ => {}
                }
            }
        }
        let sheet = Sheet::new(report_json, Vec::new());
        let document: PagedDocument = typst::compile(&sheet).output.expect("lays out");
        let mut found = Vec::new();
        for page in document.pages() {
            let mut texts = Vec::new();
            walk(&page.frame, 0.0, 0.0, &mut texts);
            let edge = page.frame.width().to_pt() - 50.0;
            for (i, a) in texts.iter().enumerate() {
                if a.2 > edge {
                    found.push(format!("{} runs off the page", a.3));
                }
                for b in &texts[i + 1..] {
                    if (a.0 - b.0).abs() < 4.0 && a.1 + 0.1 < b.2 && b.1 + 0.1 < a.2 {
                        found.push(format!("{} over {}", a.3, b.3));
                    }
                }
            }
        }
        found
    }

    /// The text on each page, and where its pictures are, for tests of where things fall.
    #[cfg(test)]
    pub(super) fn page_texts(report_json: Vec<u8>) -> Vec<String> {
        use typst::layout::{Frame, FrameItem};
        fn walk(frame: &Frame, out: &mut String) {
            for (_, item) in frame.items() {
                match item {
                    FrameItem::Text(text) => {
                        out.push_str(&text.text);
                        out.push(' ');
                    }
                    FrameItem::Group(group) => walk(&group.frame, out),
                    FrameItem::Image(..) => out.push_str("[picture] "),
                    _ => {}
                }
            }
        }
        let sheet = Sheet::new(report_json, Vec::new());
        let document: PagedDocument = typst::compile(&sheet).output.expect("lays out");
        document
            .pages()
            .iter()
            .map(|page| {
                let mut out = String::new();
                walk(&page.frame, &mut out);
                out
            })
            .collect()
    }

    pub(super) fn pdf(
        report_json: Vec<u8>,
        extra: Vec<Font>,
        standard: Standard,
    ) -> Result<Vec<u8>, String> {
        let sheet = Sheet::new(report_json, extra);
        let document: PagedDocument = typst::compile(&sheet).output.map_err(|errors| {
            let first = errors
                .first()
                .map(|e| e.message.to_string())
                .unwrap_or_default();
            crate::log::shell(format!("report layout failed: {first}"));
            format!("Tally could not lay out the PDF: {first}")
        })?;
        let mut options = PdfOptions::default();
        if standard == Standard::Ua1 {
            options.standards =
                PdfStandards::new(&[PdfStandard::Ua_1]).map_err(|e| e.message().to_string())?;
        }
        typst_pdf::pdf(&document, &options).map_err(|errors| {
            let first = errors
                .first()
                .map(|e| e.message.to_string())
                .unwrap_or_default();
            crate::log::shell(format!("PDF writing failed: {first}"));
            format!("Tally could not write the PDF: {first}")
        })
    }
}

/// Lays out `report` and returns the PDF's bytes.
pub fn render(report: &Report, standard: Standard) -> Result<Vec<u8>, String> {
    check(report)?;
    #[cfg(feature = "pdf")]
    {
        let mut json = serde_json::to_value(report).map_err(|e| e.to_string())?;
        let mut fonts = Vec::new();
        if let (Some(theme), Some(sent)) = (&report.theme, json.get_mut("theme")) {
            // Headings take the body's typeface where they have none of their own.
            for (key, name) in [
                ("body", &theme.body),
                (
                    "headings",
                    theme
                        .headings
                        .as_ref()
                        .map_or(&theme.body, |_| &theme.headings),
                ),
            ] {
                // The template names a font as Typst's own list has it.
                let found = name.as_deref().and_then(|n| layout::installed(n).ok());
                sent[key] = found
                    .as_ref()
                    .map(|faces| faces[0].info().family.clone())
                    .into();
                fonts.extend(found.into_iter().flatten());
            }
            // A logo that cannot be drawn is left out rather than losing the report.
            let small = crate::picture::Target::Fit {
                width: 8,
                height: 8,
            };
            if let Some(logo) = &theme.logo {
                if let Err(why) = crate::picture::render_to(&logo.svg, small) {
                    crate::log::shell(format!("the theme's logo was left out of a PDF: {why}"));
                    sent["logo"] = serde_json::Value::Null;
                }
            }
        }
        let json = serde_json::to_vec(&json).map_err(|e| e.to_string())?;
        layout::pdf(json, fonts, standard)
    }
    #[cfg(not(feature = "pdf"))]
    {
        let _ = standard;
        Err("This build of Tally cannot make PDFs.".into())
    }
}

/// A font a theme names that a PDF cannot use, and why.
#[derive(Debug, Serialize)]
pub struct FontTrouble {
    pub name: String,
    pub problem: FontProblem,
}

/// Which of these fonts a PDF cannot use, for the page to say so.
#[tauri::command]
pub async fn check_fonts(names: Vec<String>) -> Result<Vec<FontTrouble>, String> {
    #[cfg(feature = "pdf")]
    {
        tauri::async_runtime::spawn_blocking(move || {
            names
                .into_iter()
                .take(8)
                .filter_map(|name| {
                    let problem = layout::installed(&name).err()?;
                    Some(FontTrouble { name, problem })
                })
                .collect()
        })
        .await
        .map_err(|e| e.to_string())
    }
    #[cfg(not(feature = "pdf"))]
    {
        let _ = names;
        Ok(Vec::new())
    }
}

/// Makes the report a PDF and saves it where the person just chose in the
/// save dialog (`pick_save_path`), or in the folder just made for a set of
/// files (`pick_new_folder`), as `save_picked_file` does.
#[tauri::command]
pub async fn export_pdf<R: tauri::Runtime>(
    app: tauri::AppHandle<R>,
    path: std::path::PathBuf,
    report: serde_json::Value,
    standard: Option<Standard>,
) -> Result<std::path::PathBuf, String> {
    use tauri::Manager;
    if !app.state::<crate::files::Files>().may_write(&path) {
        return Err("Tally can only save to a place you just chose in the save dialog.".into());
    }
    let target = path.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let size = serde_json::to_vec(&report)
            .map(|v| v.len())
            .unwrap_or(usize::MAX);
        if size > MAX_REPORT {
            return Err("That report is larger than Tally can make into one PDF.".to_string());
        }
        let report: Report = serde_json::from_value(report)
            .map_err(|e| format!("The report was not in the expected form: {e}"))?;
        let bytes = render(&report, standard.unwrap_or_default())?;
        crate::files::write_atomically(&target, &bytes)
            .map_err(|e| format!("Could not save the PDF: {e}"))
    })
    .await
    .map_err(|e| e.to_string())??;
    Ok(path)
}

#[cfg(all(test, feature = "pdf"))]
mod tests {
    use super::*;

    const CHART: &str = r##"<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400" viewBox="0 0 640 400"><rect x="40" y="200" width="120" height="160" fill="#4269d0"/><rect x="200" y="120" width="120" height="240" fill="#4269d0"/><text x="40" y="390" font-size="14">Group A</text></svg>"##;

    fn sample(description: &str) -> Report {
        serde_json::from_value(serde_json::json!({
            "title": "Tally output",
            "subtitle": "File: survey.csv. 2 results.",
            "blocks": [
                {"kind": "heading", "level": 1, "text": "Frequencies: region"},
                {"kind": "note", "text": "2026-12-21 17:50; all 1,204 cases"},
                {"kind": "paragraph", "text": "Most people live in the North. #set text(red) [not markup] $x$ _plain_"},
                {"kind": "code", "text": "income_band = cut(income, [0, 20000, 40000])"},
                {"kind": "table", "caption": "Region", "columns": ["Region", "Count", "Per cent"],
                 "rows": [["North", "640", "53.2"], ["South", "564", "46.8"]], "note": "Valid cases only."},
                {"kind": "chart", "key": "r1/2", "svg": CHART, "description": description, "caption": "Count by region", "source": "Source: survey.csv · N = 1,204"}
            ]
        }))
        .unwrap()
    }

    fn text_of(pdf: &[u8]) -> String {
        String::from_utf8_lossy(pdf).into_owned()
    }

    #[test]
    fn makes_a_tagged_pdf_with_the_fonts_embedded() {
        let pdf = render(&sample("Two bars: North 640, South 564."), Standard::Tagged).unwrap();
        assert!(pdf.starts_with(b"%PDF-"));
        let text = text_of(&pdf);
        assert!(text.contains("/StructTreeRoot"), "tagged");
        assert!(text.contains("AtkinsonHyperlegibleNext"), "font embedded");
        assert!(text.contains("AtkinsonHyperlegibleMono"), "mono embedded");
        assert!(text.contains("/Lang"), "language set");
    }

    #[test]
    fn makes_pdf_ua_1_on_request() {
        let pdf = render(&sample("Two bars: North 640, South 564."), Standard::Ua1).unwrap();
        assert!(text_of(&pdf).contains("pdfuaid"), "claims PDF/UA");
    }

    const LOGO: &str = r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 32"><rect width="32" height="32" rx="6" fill="#0b5d6b"/></svg>"##;

    fn themed(body: Option<&str>) -> Report {
        let mut report = sample("Two bars: North 640, South 564.");
        report.theme = Some(Theme {
            ink: "#14213d".into(),
            muted: "#4a5568".into(),
            grid: "#e2e8f0".into(),
            paper: "#fffaf0".into(),
            accent: "#0b5d6b".into(),
            body: body.map(Into::into),
            headings: None,
            logo: Some(Logo {
                svg: LOGO.into(),
                alt: "Harbour".into(),
            }),
        });
        report
    }

    #[test]
    fn a_theme_sets_the_colours_and_logo_and_is_still_pdf_ua() {
        let plain = render(&sample("Two bars."), Standard::Ua1).unwrap();
        let pdf = text_of(&render(&themed(None), Standard::Ua1).unwrap());
        assert!(pdf.contains("pdfuaid") && pdf.contains("AtkinsonHyperlegibleNext"));
        let figures =
            |pdf: &str| pdf.matches("/S/Figure").count() + pdf.matches("/S /Figure").count();
        assert_eq!(figures(&pdf), figures(&text_of(&plain)) + 1, "the logo");
        assert!(
            pdf.contains("Harbour"),
            "the logo is named to a screen reader"
        );
    }

    #[test]
    fn a_theme_uses_a_font_of_this_computer_or_says_why_not() {
        assert_eq!(
            layout::installed("No Such Typeface").err(),
            Some(FontProblem::Missing)
        );
        let pdf = render(&themed(Some("No Such Typeface")), Standard::Tagged).unwrap();
        assert!(text_of(&pdf).contains("AtkinsonHyperlegibleNext"));
        // Whichever of these the computer has; one with none of them has nothing to check.
        for name in ["dejavu sans", "Liberation Sans", "Arial", "Helvetica"] {
            if layout::installed(name).is_ok() {
                let pdf = text_of(&render(&themed(Some(name)), Standard::Tagged).unwrap());
                assert!(!pdf.contains("AtkinsonHyperlegibleNext"), "{name} is used");
                break;
            }
        }
    }

    #[test]
    fn a_theme_that_cannot_be_drawn_is_caught() {
        let mut report = themed(None);
        report.theme.as_mut().unwrap().accent = "teal".into();
        assert!(check(&report).unwrap_err().contains("#rrggbb"));
        let mut report = themed(None);
        report.theme.as_mut().unwrap().logo.as_mut().unwrap().svg = "<svg".into();
        render(&report, Standard::Tagged).unwrap();
        report.theme.as_mut().unwrap().logo.as_mut().unwrap().alt = " ".into();
        assert!(check(&report).is_err());
    }

    #[test]
    fn a_chart_with_no_description_is_refused_in_plain_words() {
        let error = render(&sample("  "), Standard::Tagged).unwrap_err();
        assert_eq!(
            error,
            "The chart \u{201c}Count by region\u{201d} has no description, so the PDF was not made. Add one and try again."
        );
    }

    #[test]
    fn a_table_caption_stays_with_its_table() {
        // Push the table down a line at a time, so at some point it meets
        // the foot of the page; its caption must never be left behind (#272).
        for lines in 30..60 {
            let mut report = sample("Two bars.");
            report.blocks.clear();
            for i in 0..lines {
                report.blocks.push(Block::Paragraph {
                    text: format!("Filler line {i}."),
                });
            }
            report.blocks.push(Block::Table {
                caption: Some("Scores by group".into()),
                columns: vec!["Group".into(), "Mean".into()],
                rows: (0..12)
                    .map(|r| vec![format!("G{r}"), "1.0".into()])
                    .collect(),
                align: None,
                note: None,
                over: Vec::new(),
                sections: Vec::new(),
            });
            let pages = layout::page_texts(serde_json::to_vec(&report).unwrap());
            let caption = pages.iter().position(|p| p.contains("Scores by group"));
            let header = pages.iter().position(|p| p.contains("Mean"));
            assert_eq!(
                caption, header,
                "with {lines} lines the caption left its table"
            );
        }
        // A table longer than a page still starts right after the text above
        // it and runs on, with its caption on the first page.
        let mut report = sample("Two bars.");
        report.blocks = vec![
            Block::Paragraph {
                text: "Before the table.".into(),
            },
            Block::Table {
                caption: Some("Every case".into()),
                columns: vec!["Case".into(), "Score".into()],
                rows: (0..90)
                    .map(|r| vec![format!("C{r}"), "1.0".into()])
                    .collect(),
                align: None,
                note: None,
                over: Vec::new(),
                sections: Vec::new(),
            },
        ];
        let pages = layout::page_texts(serde_json::to_vec(&report).unwrap());
        assert!(pages.len() > 1, "the table runs on");
        assert!(
            pages[0].contains("Before the table.")
                && pages[0].contains("Every case")
                && pages[0].contains("C0 ")
        );
    }

    #[test]
    fn a_short_table_stays_whole_with_its_heading_and_description() {
        // As a codebook has them: a heading, a line and a short table (#350).
        for lines in 25..60 {
            let mut report = sample("Two bars.");
            report.blocks.clear();
            for i in 0..lines {
                report.blocks.push(Block::Paragraph {
                    text: format!("Filler line {i}."),
                });
            }
            report.blocks.push(Block::Heading {
                level: 2,
                text: "wave: Year of the interview".into(),
            });
            report.blocks.push(Block::Paragraph {
                text: "Whole numbers, ordinal. 240 cases with a value.".into(),
            });
            report.blocks.push(Block::Table {
                caption: Some("Values of wave".into()),
                columns: vec!["Value".into(), "Cases".into()],
                rows: vec![
                    vec!["first".into(), "118".into()],
                    vec!["second".into(), "122".into()],
                ],
                align: None,
                note: None,
                over: Vec::new(),
                sections: Vec::new(),
            });
            let pages = layout::page_texts(serde_json::to_vec(&report).unwrap());
            let on = |words: &str| pages.iter().position(|p| p.contains(words));
            let heading = on("Year of the interview");
            assert!(heading.is_some());
            for words in ["240 cases", "Values of wave", "first", "second"] {
                assert_eq!(heading, on(words), "with {lines} lines, {words} moved away");
            }
        }
    }

    /// A table of ratings as Question grid makes it, with this many groups beside the answers.
    fn over(text: &str, from: usize, to: usize) -> Over {
        Over {
            text: text.into(),
            from,
            to,
        }
    }

    fn grid(groups: usize) -> Report {
        let mut report = sample("Two bars.");
        let mut columns: Vec<String> = [
            "Question",
            "Strongly disagree",
            "Disagree",
            "Neither agree nor disagree",
            "Agree",
            "Strongly agree",
            "Agree or Strongly agree",
            "Mean",
            "Cases",
        ]
        .map(String::from)
        .to_vec();
        columns.extend((0..groups).map(|g| format!("Constituency {g}")));
        let rows = [
            "The staff at the centre are friendly and know what they are doing",
            "Parking",
            "I would recommend the centre to my neighbours",
        ]
        .map(|question| {
            let mut row = vec![question.to_string()];
            row.extend((1..columns.len()).map(|c| {
                if c == 8 {
                    "1,204".to_string()
                } else {
                    "20.9%".to_string()
                }
            }));
            row
        })
        .to_vec();
        report.blocks = vec![
            Block::Paragraph {
                text: "Before the table.".into(),
            },
            Block::Table {
                caption: Some("How each question was answered".into()),
                columns,
                rows,
                align: None,
                note: Some("Under the table.".into()),
                over: match groups {
                    0 => Vec::new(),
                    1 => vec![over("Where they live", 9, 10)],
                    _ => vec![
                        over("Where they live", 9, 9 + groups / 2),
                        over("How long they have lived there", 9 + groups / 2, 9 + groups),
                    ],
                },
                sections: Vec::new(),
            },
            Block::Paragraph {
                text: "After the table.".into(),
            },
        ];
        report
    }

    #[test]
    fn no_word_of_a_wide_table_prints_over_another() {
        // The questions were crushed into a strip, and "Question" ran into the heading beside it (#388).
        for groups in [0, 1, 3, 6] {
            let json = serde_json::to_vec(&grid(groups)).unwrap();
            assert_eq!(
                layout::collisions(json.clone()),
                Vec::<String>::new(),
                "with {groups} groups"
            );
            // Too wide for a page upright, a table gets one on its side, and the words around it do not.
            let pages = layout::page_texts(json);
            assert_eq!(
                pages.len(),
                if groups < 3 { 1 } else { 3 },
                "with {groups} groups"
            );
        }
    }

    #[test]
    fn the_heading_over_a_tables_columns_is_printed() {
        // The question a crosstab's columns come from was left out (#394).
        let text = |groups| {
            layout::page_texts(serde_json::to_vec(&grid(groups)).unwrap())
                .concat()
                .contains("Where they live")
        };
        assert!(text(4) && !text(0));
        // A gap between two of them, one over the names of the rows, one past the last column, and one over nothing.
        for places in [
            vec![(9, 10), (11, 12)],
            vec![(0, 12)],
            vec![(9, 13)],
            vec![(9, 9), (9, 12)],
        ] {
            let mut report = grid(3);
            assert!(check(&report).is_ok());
            if let Block::Table { over: at, .. } = &mut report.blocks[1] {
                *at = places
                    .into_iter()
                    .map(|(a, b)| over("Region", a, b))
                    .collect();
            }
            assert!(check(&report).unwrap_err().contains("heading over"));
        }
    }

    #[test]
    fn a_charts_caption_and_source_stay_on_its_page() {
        // The caption of a tall chart fell on the page after it (#394).
        let tall = r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 1200" width="720" height="1200"><rect width="720" height="1200" fill="#4a5568"/></svg>"##;
        for lines in 0..30 {
            let mut report = sample("Two bars.");
            report.blocks = (0..lines)
                .map(|i| Block::Paragraph {
                    text: format!("Filler line {i}."),
                })
                .collect();
            report.blocks.push(Block::Chart {
                svg: tall.into(),
                description: "Thirty rows.".into(),
                caption: Some("Two kinds of case".into()),
                source: Some("Source: survey".into()),
                key: None,
            });
            let json = serde_json::to_vec(&report).unwrap();
            let pages = layout::page_texts(json);
            let on = |words: &str| pages.iter().position(|p| p.contains(words));
            assert_eq!(on("[picture]"), on("Two kinds"), "with {lines} lines");
            assert_eq!(on("[picture]"), on("Source: survey"), "with {lines} lines");
        }
    }

    #[test]
    fn a_heading_and_its_note_stay_with_what_follows() {
        // A result's heading and date must not be left at the foot of a page.
        for lines in 30..60 {
            let mut report = sample("Two bars.");
            report.blocks.clear();
            for i in 0..lines {
                report.blocks.push(Block::Paragraph {
                    text: format!("Filler line {i}."),
                });
            }
            report.blocks.push(Block::Heading {
                level: 2,
                text: "Frequencies".into(),
            });
            report.blocks.push(Block::Note {
                text: "2026-12-22 08:04".into(),
            });
            report.blocks.push(Block::Paragraph {
                text: "The most common answer was a.".into(),
            });
            let pages = layout::page_texts(serde_json::to_vec(&report).unwrap());
            let heading = pages.iter().position(|p| p.contains("Frequencies"));
            let body = pages.iter().position(|p| p.contains("most common"));
            assert_eq!(
                heading, body,
                "with {lines} lines the heading was left behind"
            );
        }
    }

    #[test]
    fn greek_letters_and_arrows_have_a_font() {
        // Atkinson Hyperlegible is Latin only; these come from the Noto fallbacks.
        let mut report = sample("Two bars.");
        report.blocks.push(Block::Paragraph { text: "\u{3c7}\u{b2}(2) = 4.1, \u{3b7}\u{b2} = 0.12, Cronbach\u{2019}s \u{3b1} = 0.81, \u{39b} = 0.7".into() });
        report.blocks.push(Block::Paragraph {
            text: "p \u{2264} .05 \u{2192} \u{2191} \u{2261} \u{221a}".into(),
        });
        let pdf = text_of(&render(&report, Standard::Tagged).unwrap());
        assert!(pdf.contains("NotoSans-"), "Greek from Noto Sans");
        assert!(pdf.contains("NotoSansMath"), "signs from Noto Sans Math");
    }

    #[test]
    fn report_text_is_never_run_as_typst() {
        // Text that would read a file or change the layout if it were markup.
        let mut report = sample("Two bars.");
        report.blocks.push(Block::Paragraph {
            text: "#read(\"/etc/passwd\") #include \"/report.typ\"".into(),
        });
        report.title = "#panic(\"no\")".into();
        render(&report, Standard::Tagged).unwrap();
    }

    #[test]
    fn checks_the_shape_first() {
        let mut report = sample("Two bars.");
        report.blocks.push(Block::Table {
            caption: None,
            columns: vec!["A".into()],
            rows: vec![vec!["1".into(), "2".into()]],
            align: None,
            note: None,
            over: Vec::new(),
            sections: Vec::new(),
        });
        assert!(render(&report, Standard::Tagged)
            .unwrap_err()
            .contains("rows that do not match"));
        let mut report = sample("Two bars.");
        report.lang = "english".into();
        assert!(check(&report).is_err());
        let mut report = sample("Two bars.");
        report.title = " ".into();
        assert!(check(&report).is_err());
    }

    /// Writes sample PDFs to the folder named by TALLY_PDF_SAMPLES, for
    /// veraPDF to check in CI (#99): sample-ua1.pdf must pass PDF/UA-1.
    #[test]
    fn writes_samples_for_verapdf() {
        let Some(dir) = std::env::var_os("TALLY_PDF_SAMPLES") else {
            return;
        };
        let dir = std::path::PathBuf::from(dir);
        std::fs::create_dir_all(&dir).unwrap();
        let mut report = sample("Two bars: North 640, South 564.");
        report.blocks.push(Block::Heading {
            text: "Method".into(),
            level: 2,
        });
        report.blocks.push(Block::Code {
            text: "income_band = cut(income, [0, 20000, 40000])".into(),
        });
        std::fs::write(
            dir.join("sample-ua1.pdf"),
            render(&report, Standard::Ua1).unwrap(),
        )
        .unwrap();
        std::fs::write(
            dir.join("grid-ua1.pdf"),
            render(&grid(1), Standard::Ua1).unwrap(),
        )
        .unwrap();
        std::fs::write(
            dir.join("wide-ua1.pdf"),
            render(&grid(6), Standard::Ua1).unwrap(),
        )
        .unwrap();
        std::fs::write(
            dir.join("themed-ua1.pdf"),
            render(&themed(None), Standard::Ua1).unwrap(),
        )
        .unwrap();
        std::fs::write(
            dir.join("sample-tagged.pdf"),
            render(&report, Standard::Tagged).unwrap(),
        )
        .unwrap();
    }

    #[test]
    fn fonts_are_the_ones_recorded() {
        use sha2::{Digest, Sha256};
        let recorded = include_str!("../fonts/README.md");
        for (name, data) in layout::FONT_FILES {
            let hash: String = Sha256::digest(data)
                .iter()
                .map(|b| format!("{b:02x}"))
                .collect();
            assert!(
                recorded.contains(&format!("{hash}  {name}")),
                "{name} does not match fonts/README.md"
            );
        }
    }
}
