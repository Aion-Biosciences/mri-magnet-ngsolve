"""Opt-in inner-magnet presets; dimensions in mm, remanence in tesla."""

# The grade does not identify a vendor or an individual magnet's measured Br.
# 1.20 T is an editable nominal value within the manufacturer's N35 range.
# mu_r=1.05 retains the application's linear permanent-magnet approximation.
MAGNET_PRESETS = [
    dict(id="n35_square_4p4", name="N35・4.4 × 4.4 mm",
         type=dict(kind="rectangle", width_mm=4.4, height_mm=4.4,
                   material_id="N35", Br_T=1.20, mu_r=1.05),
         material=dict(id="N35", name="N35", kind="magnet", mu_r=1.05,
                       source=dict(kind="nominal_preset", Br_range_T=[1.17, 1.22],
                                   url="https://smmagnetics.com/pages/neodymium-material-specs",
                                   note="Br=1.20 Tは公称初期値、μr=1.05は線形モデルの仮定。型ごとに編集可能。")),
         note="断面4.4 × 4.4 mm。初期値 |Br| = 1.20 T、μr = 1.05（編集可）。奥行・分割数は別設定。"),
]
