from __future__ import annotations

from dataclasses import dataclass


Color = tuple[int, int, int]


@dataclass(frozen=True)
class ThemePalette:
    theme_id: str
    label: str
    description: str
    bg: Color
    panel: Color
    panel_alt: Color
    selected: Color
    border: Color
    text: Color
    muted: Color
    accent: Color
    accent_alt: Color
    success: Color
    warning: Color
    error: Color


THEMES: tuple[ThemePalette, ...] = (
    ThemePalette(
        theme_id="main-theme",
        label="Main theme",
        description="The default Falke+Blikk palette with cool blue highlights and dark panels.",
        bg=(13, 17, 23),
        panel=(22, 27, 34),
        panel_alt=(16, 20, 26),
        selected=(29, 49, 97),
        border=(48, 54, 61),
        text=(230, 237, 243),
        muted=(139, 148, 158),
        accent=(88, 166, 255),
        accent_alt=(31, 111, 235),
        success=(63, 185, 80),
        warning=(210, 153, 34),
        error=(248, 81, 73),
    ),
    ThemePalette(
        theme_id="light-theme",
        label="Light theme",
        description="A bright variant with soft panels and darker text for daytime terminal work.",
        bg=(245, 247, 250),
        panel=(255, 255, 255),
        panel_alt=(236, 240, 245),
        selected=(190, 220, 255),
        border=(153, 163, 176),
        text=(29, 37, 49),
        muted=(95, 107, 123),
        accent=(0, 104, 201),
        accent_alt=(0, 82, 163),
        success=(24, 138, 70),
        warning=(181, 126, 0),
        error=(196, 52, 52),
    ),
    ThemePalette(
        theme_id="horde-tema",
        label="Horde-tema",
        description="A Horde-inspired dark palette based on horde.no's deep indigo, charcoal, and light neutral colors.",
        bg=(34, 34, 34),
        panel=(15, 11, 54),
        panel_alt=(34, 34, 34),
        selected=(142, 161, 255),
        border=(242, 242, 242),
        text=(242, 242, 242),
        muted=(196, 196, 196),
        accent=(255, 255, 255),
        accent_alt=(15, 11, 54),
        success=(242, 242, 242),
        warning=(255, 255, 255),
        error=(255, 255, 255),
    ),
)

THEME_BY_ID = {theme.theme_id: theme for theme in THEMES}
DEFAULT_THEME_ID = THEMES[0].theme_id


def get_theme(theme_id: str) -> ThemePalette:
    """Return a known theme, falling back to the default palette."""
    return THEME_BY_ID.get(theme_id, THEME_BY_ID[DEFAULT_THEME_ID])
