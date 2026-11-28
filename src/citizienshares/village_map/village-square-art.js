function drawVillageSquare(canvas, buildings, activeIndex, placement = null) {
  return renderVillageArtwork(canvas, buildings, activeIndex, null, placement);
}

function drawVillagePiece(canvas, id) {
  renderVillageArtwork(canvas, [], -1, id);
}

function renderVillageArtwork(canvas, buildings, activeIndex, pieceId, placement = null) {
  const single = pieceId !== null;
  const width = single ? 120 : 680;
  const height = single ? 85 : 340;
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
  const ctx = canvas.getContext("2d");
  const ink = "#342e45";
  const darkTeal = "#26625d";
  const cream = "#fff0c4";
  const lime = "#edfc88";
  const sites = [
    [65, 193],
    [205, 201],
    [204, 63],
  ];
  const choices = Array.isArray(buildings) ? buildings : [];
  const toScreen = (x, z, h = 0) => [338 + x - z, 44 + (x + z) * 0.47 - h];
  const centers = sites.map(([x, z]) => {
    const [px, py] = toScreen(x, z);
    return { x: px / 680, y: py / 340 };
  });
  if (!ctx) return centers;
  ctx.save();
  ctx.resetTransform();
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  function shape(points, fill, outline = null, width = 1.5) {
    ctx.beginPath();
    points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.closePath();
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (outline) {
      ctx.strokeStyle = outline;
      ctx.lineWidth = width;
      ctx.stroke();
    }
  }
  function stroke(points, color, width = 1.4) {
    ctx.beginPath();
    points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  }
  function oval(x, y, rx, ry, color) {
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
  }
  function rect(x, y, w, h, color) {
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
  }
  function face(points, color, outline = null, width = 1.4) {
    shape(
      points.map((p) => toScreen(...p)),
      color,
      outline,
      width,
    );
  }
  function line(points, color, width = 1.4) {
    stroke(
      points.map((p) => toScreen(...p)),
      color,
      width,
    );
  }
  function tile(x, z, w, d, color, edge = null, h = 0, width = 1.4) {
    face(
      [
        [x, z, h],
        [x + w, z, h],
        [x + w, z + d, h],
        [x, z + d, h],
      ],
      color,
      edge,
      width,
    );
  }
  function box(x, z, w, d, h, top, front, side, base = 0, edge = ink) {
    face(
      [
        [x, z + d, base],
        [x + w, z + d, base],
        [x + w, z + d, base + h],
        [x, z + d, base + h],
      ],
      front,
      edge,
    );
    face(
      [
        [x + w, z, base],
        [x + w, z + d, base],
        [x + w, z + d, base + h],
        [x + w, z, base + h],
      ],
      side,
      edge,
    );
    tile(x, z, w, d, top, edge, base + h);
  }
  function windowFront(x, z, w, bottom, height) {
    face(
      [
        [x, z, bottom],
        [x + w, z, bottom],
        [x + w, z, bottom + height],
        [x, z, bottom + height],
      ],
      "#416a72",
      ink,
      1,
    );
    line(
      [
        [x + 2, z, bottom + height - 2],
        [x + w - 2, z, bottom + height - 2],
      ],
      "#b9e7c6",
      1.5,
    );
    line(
      [
        [x + w * 0.55, z, bottom + 1],
        [x + w * 0.55, z, bottom + height - 1],
      ],
      "#ffdfa5",
      1.4,
    );
    line(
      [
        [x - 1, z, bottom],
        [x + w + 1, z, bottom],
      ],
      ink,
      1.6,
    );
  }
  function windowSide(x, z, d, bottom, height) {
    face(
      [
        [x, z, bottom],
        [x, z + d, bottom],
        [x, z + d, bottom + height],
        [x, z, bottom + height],
      ],
      "#4b6572",
      ink,
      1,
    );
    line(
      [
        [x, z + 1, bottom + height - 2],
        [x, z + d - 1, bottom + height - 2],
      ],
      "#a0c7bf",
      1.2,
    );
  }
  function roof(x, z, w, d, h, rise, color, far, gable) {
    const a = x - 3,
      b = z - 3,
      c = x + w + 3,
      e = z + d + 3,
      m = z + d / 2;
    face(
      [
        [a, b, h],
        [c, b, h],
        [c, m, h + rise],
        [a, m, h + rise],
      ],
      far,
      ink,
    );
    face(
      [
        [c, b, h],
        [c, e, h],
        [c, m, h + rise],
      ],
      gable,
      ink,
    );
    face(
      [
        [a, e, h],
        [c, e, h],
        [c, m, h + rise],
        [a, m, h + rise],
      ],
      color,
      ink,
    );
    for (let t = a + 9; t < c - 3; t += 9)
      line(
        [
          [t, m + 1, h + rise - 1],
          [t, e - 1, h + 1],
        ],
        far,
        1,
      );
    line(
      [
        [a, m, h + rise],
        [c, m, h + rise],
      ],
      "#fff0c4",
      1.6,
    );
  }
  function cast(x, z, w, d, reach = 7) {
    face(
      [
        [x, z + d],
        [x + w, z],
        [x + w + reach, z + reach],
        [x + w + reach, z + d + reach],
        [x + reach, z + d + reach],
      ],
      "#85a27c",
    );
  }

  function drawGround() {
    // Apricot print ground and the little emblems around the model.
    ctx.fillStyle = "#f9dfba";
    ctx.fillRect(0, 0, 680, 340);
    for (let y = 3; y < 340; y += 8) for (let x = (y % 3) * 3; x < 680; x += 10) rect(x, y, 1, 1, "#f1cea5");
    oval(80, 66, 29, 29, "#ffae77");
    oval(80, 66, 23, 23, "#ffbc83");
    function cloud(x, y, s) {
      const p = [
        [0, 10],
        [8, 10],
        [8, 6],
        [17, 6],
        [17, 2],
        [29, 2],
        [29, 0],
        [39, 0],
        [39, 5],
        [47, 5],
        [47, 9],
        [55, 9],
        [55, 13],
        [0, 13],
      ];
      shape(
        p.map(([a, b]) => [x + a * s, y + b * s]),
        "#fff1d5",
      );
      rect(x + 8 * s, y + 13 * s, 40 * s, 1.9 * s, "#e9c69e");
    }
    cloud(38, 74, 0.84);
    cloud(113, 33, 0.71);
    cloud(527, 38, 0.96);
    cloud(612, 96, 0.61);
    function bird(x, y, s) {
      stroke(
        [
          [x - 4 * s, y - s],
          [x - 1.5 * s, y],
          [x, y + 2 * s],
          [x + 2 * s, y],
          [x + 5 * s, y - s],
        ],
        "#966e70",
        1.5,
      );
    }
    bird(118, 72, 1);
    bird(127, 64, 0.7);
    bird(547, 76, 0.85);
    [
      [38, 168],
      [82, 217],
      [596, 232],
      [622, 160],
      [161, 265],
      [503, 281],
    ].forEach(([x, y]) => {
      stroke(
        [
          [x - 3, y],
          [x + 3, y],
        ],
        "#dfb88f",
        1,
      );
      stroke(
        [
          [x, y - 3],
          [x, y + 3],
        ],
        "#dfb88f",
        1,
      );
    });
    // The plinth sits above a separate printed shadow, like a cut-paper model.
    shape(
      [
        [72, 186],
        [342, 60],
        [623, 188],
        [350, 321],
      ],
      "#e9bf99",
    );
    shape(
      [
        [74, 182],
        [340, 58],
        [615, 186],
        [345, 314],
      ],
      "#d6b095",
    );
    const size = 270;
    box(0, 0, size, size, 9, "#a9c993", "#cc987b", "#987d7d", -9);
    line(
      [
        [0, size, -3],
        [size, size, -3],
        [size, 0, -3],
      ],
      "#f2c193",
      1.3,
    );
    for (let i = 11; i < size; i += 18) {
      line(
        [
          [i, size, -5],
          [i + 2, size, -6],
        ],
        "#926f6c",
        1.3,
      );
      line(
        [
          [size, i, -5],
          [size, i + 2, -5],
        ],
        "#745f65",
        1.3,
      );
    }
    tile(2, 2, 266, 266, "#a8c996");
    for (let x = 6; x < 267; x += 8)
      for (let z = 7; z < 267; z += 9) {
        const k = (x * 7 + z * 11) % 17;
        if (k < 5) {
          const [a, b] = toScreen(x, z);
          rect(a, b, (k % 2) + 1, 1, k < 2 ? "#83a980" : "#c5d59b");
        }
      }
    // A pair of paved village streets, gutters, lane paint and a zebra crossing.
    for (const [x, z, w, d] of [
      [120, 1, 31, 268],
      [1, 119, 268, 32],
    ])
      tile(x, z, w, d, "#eed5a8", ink, 0, 1);
    for (const [x, z, w, d] of [
      [124, 1, 23, 268],
      [1, 123, 268, 23],
    ])
      tile(x, z, w, d, "#78888d");
    for (let n = 4; n < 266; n += 17) {
      if (n < 110 || n > 155) {
        tile(135, n, 1.5, 7, "#eacda6");
        tile(n, 134, 7, 1.5, "#eacda6");
      }
    }
    for (let n = 125; n < 146; n += 4) {
      tile(n, 111, 2, 7, "#fff0c4");
      tile(154, n, 7, 2, "#fff0c4");
    }
    tile(128, 127, 14, 14, "#849599");
    // Work yards maintain their footprint as the player changes the buildings.
    sites.forEach(([x, z], i) => {
      const on = i === activeIndex;
      tile(x - 44, z - 44, 88, 88, "#97ae81", null, -1);
      box(
        x - 44,
        z - 44,
        86,
        86,
        2,
        on ? lime : "#f7dfad",
        on ? darkTeal : "#ae997c",
        on ? darkTeal : "#bbaa88",
        0,
        on ? darkTeal : "#718c73",
      );
      tile(x - 39, z - 39, 76, 76, on ? "#eccb93" : "#d9c6a0", null, 2);
      for (let t = -33; t < 34; t += 9) {
        line(
          [
            [x + t, z - 36, 2],
            [x + t + 4, z - 36, 2],
          ],
          "#a68c74",
          0.9,
        );
        line(
          [
            [x - 36, z + t, 2],
            [x - 36, z + t + 4, 2],
          ],
          "#a68c74",
          0.9,
        );
      }
      if (!choices[i]) {
        tile(x - 12, z - 12, 24, 24, on ? "#38685f" : "#829b80", null, 2.3);
        line(
          [
            [x - 6, z, 3],
            [x + 6, z, 3],
          ],
          cream,
          2.6,
        );
        line(
          [
            [x, z - 6, 3],
            [x, z + 6, 3],
          ],
          cream,
          2.6,
        );
        for (const [dx, dz] of [
          [-31, -31],
          [-31, 31],
          [31, -31],
          [31, 31],
        ]) {
          box(x + dx, z + dz, 2.5, 2.5, 5, on ? "#f8fb99" : "#f3d3a0", "#b9755b", "#835d58", 2, "#715c58");
        }
      }
    });
  }
  function tree(x, z, height = 27, kind = "leaf") {
    const [a, b] = toScreen(x, z);
    oval(a + 5, b + 1, height * 0.34, height * 0.12, "#829d7b");
    rect(a - 1.6, b - height * 0.55, 3.4, height * 0.55, "#795b58");
    stroke(
      [
        [a, b - 5],
        [a - 4, b - 12],
      ],
      "#795b58",
      2,
    );
    const k = height / 28;
    const canopy = [
      [-10, -13],
      [-12, -17],
      [-9, -19],
      [-9, -23],
      [-5, -24],
      [-3, -29],
      [3, -30],
      [5, -26],
      [9, -25],
      [9, -21],
      [12, -19],
      [11, -14],
      [5, -11],
      [-3, -10],
    ];
    const colors =
      kind === "rose"
        ? ["#bd7173", "#e49085", "#f3b188"]
        : kind === "gold"
          ? ["#c68c55", "#edb967", "#ffe094"]
          : ["#427b70", "#71a789", "#abd19a"];
    shape(
      canopy.map(([u, v]) => [a + u * k, b + v * k]),
      colors[0],
      ink,
      1.4,
    );
    shape(
      [
        [-10, -17],
        [-7, -23],
        [-3, -24],
        [-2, -27],
        [2, -28],
        [6, -24],
        [4, -21],
        [6, -19],
        [1, -17],
        [-1, -13],
        [-6, -13],
      ].map(([u, v]) => [a + u * k, b + v * k]),
      colors[1],
    );
    rect(a - 5 * k, b - 22 * k, 4 * k, 2 * k, colors[2]);
    rect(a - 1 * k, b - 25 * k, 3 * k, 2 * k, colors[2]);
    if (kind === "fruit")
      for (const [u, v] of [
        [-7, -15],
        [4, -19],
        [2, -24],
        [6, -14],
      ]) {
        rect(a + u * k, b + v * k, 3 * k, 3 * k, "#dd685e");
      }
  }
  function cottage(x, z, w, d, h, scheme) {
    cast(x, z, w, d, 5);
    box(x, z, w, d, h, cream, scheme[0], scheme[1]);
    for (let i = 4; i < w - 4; i += 12) windowFront(x + i, z + d, 6, 7, 7);
    windowSide(x + w, z + 4, 6, 7, 7);
    roof(x, z, w, d, h + 1, 12, scheme[2], scheme[3], scheme[1]);
    box(x + w - 8, z + 4, 4, 4, 8, "#f1bb91", "#ad7675", "#875b6a", h + 6);
  }
  function lamp(x, z) {
    const [a, b] = toScreen(x, z);
    rect(a - 2, b - 2, 5, 2, "#687a72");
    stroke(
      [
        [a, b - 1],
        [a, b - 15],
        [a + 3, b - 17],
      ],
      ink,
      1.7,
    );
    rect(a + 2, b - 18, 5, 4, ink);
    rect(a + 3, b - 17, 3, 2, lime);
  }
  function crate(x, z, w = 8) {
    box(x, z, w, 5, 4, "#e6b16a", "#d29458", "#b17c56", 2, "#715752");
    line(
      [
        [x + 1, z + 5, 3],
        [x + w - 1, z + 5, 5],
      ],
      "#885e4b",
      1,
    );
  }
  function grocery(cx, cz) {
    const x = cx - 25,
      z = cz - 20,
      w = 48,
      d = 35;
    cast(x, z, w, d);
    box(x, z, w, d, 28, cream, "#f4c78a", "#d79c7e", 2);
    for (const n of [4, 16, 32]) windowFront(x + n, z + d, 9, 6, 12);
    windowSide(x + w, z + 5, 12, 10, 10);
    box(x - 1, z - 1, w + 2, d + 2, 3, "#44a19a", "#337c79", "#326b75", 30);
    tile(x + 3, z + 3, w - 6, d - 6, "#79b4a2", null, 33);
    face(
      [
        [x + 1, z + d, 29],
        [x + w - 1, z + d, 29],
        [x + w - 1, z + d, 23],
        [x + 1, z + d, 23],
      ],
      "#337a70",
      ink,
      1,
    );
    for (let n = 8; n < w - 7; n += 8)
      line(
        [
          [x + n, z + d, 26],
          [x + n + 4, z + d, 26],
        ],
        cream,
        1.4,
      );
    for (let i = 0; i < 8; i++) {
      const a = x + i * 6,
        b = a + 6,
        c = i % 2 ? "#fff0c7" : "#ec7968";
      face(
        [
          [a, z + d, 22],
          [b, z + d, 22],
          [b, z + d + 9, 17],
          [a, z + d + 9, 17],
        ],
        c,
        ink,
        0.65,
      );
      face(
        [
          [a, z + d + 9, 17],
          [b, z + d + 9, 17],
          [b, z + d + 9, 14],
          [a, z + d + 9, 14],
        ],
        i % 2 ? "#e8d2a1" : "#c85c59",
        ink,
        0.65,
      );
    }
    crate(cx + 18, cz + 24);
    crate(cx + 11, cz + 29);
  }
  function greenhouse(cx, cz) {
    const x = cx - 25,
      z = cz - 20,
      w = 50,
      d = 38,
      h = 19,
      rise = 17;
    cast(x, z, w, d);
    box(x, z, w, d, h, "#bbdfc1", "#83c8ae", "#65aaa4", 2);
    for (let t = 3; t < w - 3; t += 8) {
      const [a, b] = toScreen(x + t, z + d - 1, 7);
      oval(a, b, 4, 3, "#548e67");
    }
    roof(x, z, w, d, h + 2, rise, "#a6e3cc", "#69b6af", "#83c9bd");
    for (let t = 0; t <= w; t += 10) {
      line(
        [
          [x + t, z + d, 2],
          [x + t, z + d, h + 2],
          [x + t, z + d / 2, h + 2 + rise],
        ],
        "#326c69",
        1.7,
      );
      line(
        [
          [x + t + 2, z + d, h + 3],
          [x + t + 2, z + d / 2, h + rise + 1],
        ],
        "#d4f5d9",
        1.2,
      );
    }
    for (let t = 7; t < d; t += 9)
      line(
        [
          [x + w, z + t, 3],
          [x + w, z + t, h + 2],
        ],
        "#3f807c",
        1.5,
      );
    line(
      [
        [x, z + d, 13],
        [x + w, z + d, 13],
      ],
      "#d0eed0",
      1.6,
    );
    crate(cx + 13, cz + 24);
  }
  function workshop(cx, cz) {
    const x = cx - 24,
      z = cz - 20,
      w = 48,
      d = 37;
    cast(x, z, w, d);
    box(x, z, w, d, 26, cream, "#a393bd", "#786e98", 2);
    box(x + 7, z + 3, 6, 6, 37, "#e3ae9d", "#aa7d87", "#805e74", 2);
    for (let n = 0; n < 3; n++) {
      const left = x + n * 16;
      face(
        [
          [left + 14, z - 1, 38],
          [left + 14, z + d + 2, 38],
          [left + 16, z + d + 2, 28],
          [left + 16, z - 1, 28],
        ],
        "#80adb0",
        ink,
        1.2,
      );
      for (let t = 5; t < d; t += 9)
        line(
          [
            [left + 14, z + t, 37],
            [left + 16, z + t, 29],
          ],
          ink,
          1,
        );
      face(
        [
          [left, z + d + 2, 28],
          [left + 16, z + d + 2, 28],
          [left + 14, z + d + 2, 38],
        ],
        "#f2c37d",
        ink,
        1.2,
      );
      face(
        [
          [left, z - 1, 28],
          [left + 14, z - 1, 38],
          [left + 14, z + d + 2, 38],
          [left, z + d + 2, 28],
        ],
        "#75698d",
        ink,
        1.4,
      );
      line(
        [
          [left + 13, z, 38],
          [left + 13, z + d, 38],
        ],
        "#b9abca",
        1.5,
      );
    }
    for (let t = 4; t < 30; t += 11) windowFront(x + t, z + d, 8, 11, 8);
    face(
      [
        [x + 35, z + d, 2],
        [x + 45, z + d, 2],
        [x + 45, z + d, 19],
        [x + 35, z + d, 19],
      ],
      "#55566d",
      ink,
    );
    for (let t = 5; t < 18; t += 4)
      line(
        [
          [x + 36, z + d, t],
          [x + 44, z + d, t],
        ],
        "#8a889b",
        1,
      );
    windowSide(x + w, z + 8, 15, 9, 10);
    crate(cx + 15, cz + 26);
  }
  function hall(cx, cz) {
    const x = cx - 25,
      z = cz - 17,
      w = 48,
      d = 34;
    cast(x, z, w, d);
    box(x, z, w, d, 25, cream, "#f7dcab", "#d7a783", 2);
    for (const n of [5, 15, 31, 39]) windowFront(x + n, z + d, 5, 8, 10);
    face(
      [
        [x + 22, z + d, 2],
        [x + 29, z + d, 2],
        [x + 29, z + d, 14],
        [x + 26, z + d, 17],
        [x + 22, z + d, 14],
      ],
      "#526968",
      ink,
      1,
    );
    line(
      [
        [x + 25.5, z + d, 2],
        [x + 25.5, z + d, 15],
      ],
      "#dbc49b",
      1,
    );
    tile(x + 21, z + d + 1, 10, 3, "#dad2b0", ink, 2, 0.75);
    roof(x, z, w, d, 28, 16, "#dc7169", "#a35965", "#e6b089");
    box(cx - 5, cz - 3, 11, 10, 14, cream, "#f5d2a3", "#d7a78a", 39);
    const [a, b] = toScreen(cx + 1, cz + 7, 46);
    oval(a, b, 3.5, 3.5, ink);
    oval(a, b, 2.6, 2.6, cream);
    stroke(
      [
        [a, b - 1.5],
        [a, b],
        [a + 1.3, b + 0.5],
      ],
      ink,
      0.9,
    );
    face(
      [
        [cx - 7, cz + 9, 53],
        [cx + 8, cz + 9, 53],
        [cx, cz + 1, 65],
      ],
      "#b96673",
      ink,
      1.3,
    );
    face(
      [
        [cx + 8, cz - 5, 53],
        [cx + 8, cz + 9, 53],
        [cx, cz + 1, 65],
      ],
      "#805d75",
      ink,
      1.3,
    );
    line(
      [
        [cx, cz + 1, 65],
        [cx, cz + 1, 72],
      ],
      ink,
      1.2,
    );
    const [u, v] = toScreen(cx, cz + 1, 72);
    shape(
      [
        [u, v],
        [u + 8, v + 1],
        [u, v + 4],
      ],
      "#50a79a",
      ink,
      0.6,
    );
  }
  function solar(cx, cz) {
    for (let row = 0; row < 2; row++) {
      const x = cx - 27,
        z = cz - 23 + row * 25,
        w = 50,
        d = 17,
        hi = 18,
        lo = 7;
      cast(x, z, w, d, 4);
      for (const a of [x + 4, x + w - 5])
        line(
          [
            [a, z + 4, 2],
            [a, z + 4, hi - 2],
          ],
          ink,
          2.4,
        );
      face(
        [
          [x, z, hi],
          [x + w, z, hi],
          [x + w, z + d, lo],
          [x, z + d, lo],
        ],
        "#435b82",
        ink,
        2,
      );
      for (let i = 0; i <= w; i += 10)
        line(
          [
            [x + i, z, hi],
            [x + i, z + d, lo],
          ],
          "#92c8d4",
          1,
        );
      line(
        [
          [x, z + d / 2, (hi + lo) / 2],
          [x + w, z + d / 2, (hi + lo) / 2],
        ],
        "#92c8d4",
        1,
      );
      line(
        [
          [x + 2, z, hi],
          [x + w - 2, z, hi],
        ],
        "#e3f3d9",
        1.4,
      );
    }
    box(cx + 17, cz + 25, 9, 7, 9, "#e6db8e", "#f0c472", "#b28f61", 2);
  }
  function orchard(cx, cz) {
    for (const [u, v] of [
      [-17, -18],
      [14, -18],
      [-17, 15],
      [14, 15],
    ]) {
      tile(cx + u - 8, cz + v - 8, 16, 16, "#ad9974", null, 2);
      tree(cx + u, cz + v, 29, "fruit");
    }
    crate(cx + 14, cz + 27);
    crate(cx + 23, cz + 27);
  }
  const renderers = { grocery, greenhouse, workshop, hall, solar, orchard };
  if (single) {
    ctx.clearRect(0, 0, width, height);
    const scale = pieceId === "hall" ? 0.84 : 0.96;
    const base = pieceId === "hall" ? 64 : 55;
    ctx.setTransform(scale, 0, 0, scale, 60 - 338 * scale, base - 44 * scale);
    box(-29, -29, 58, 58, 2, "#e7d7aa", "#cba98c", "#ad998e", -1, "#62776c");
    if (Object.hasOwn(renderers, pieceId)) renderers[pieceId](0, 0);
    ctx.restore();
    return;
  }
  drawGround();
  const objects = [];
  function add(x, z, fn) {
    objects.push({ depth: x + z, draw: fn });
  }
  // A fixed residential block and street furniture make the empty board feel lived in.
  add(35, 33, () => cottage(20, 18, 31, 26, 18, ["#f3c38d", "#d0a083", "#de847b", "#ac666c"]));
  add(83, 31, () => cottage(65, 18, 32, 25, 21, ["#f4d4a5", "#d0ac8c", "#75a8a1", "#467f83"]));
  add(60, 73, () => cottage(43, 59, 32, 27, 19, ["#e2c9a6", "#c29789", "#a28aaa", "#796a8d"]));
  for (const [x, z, h, k] of [
    [12, 55, 23, "leaf"],
    [16, 76, 27, "gold"],
    [17, 102, 26, "leaf"],
    [54, 11, 20, "rose"],
    [102, 13, 25, "leaf"],
    [107, 91, 20, "gold"],
    [8, 231, 20, "leaf"],
    [250, 18, 22, "rose"],
    [255, 93, 21, "leaf"],
    [95, 254, 21, "gold"],
    [259, 241, 21, "leaf"],
  ]) {
    add(x, z, () => tree(x, z, h, k));
  }
  for (const [x, z] of [
    [115, 58],
    [156, 182],
    [69, 154],
    [218, 117],
  ])
    add(x, z, () => lamp(x, z));
  for (const [x, z] of [
    [31, 105],
    [54, 107],
    [81, 108],
  ]) {
    add(x, z, () => {
      box(x, z, 12, 3, 3, "#d6aa76", "#ae866e", "#99726d", 2);
      line(
        [
          [x + 1, z + 3, 2],
          [x + 1, z + 3, 0],
        ],
        ink,
        1,
      );
    });
  }
  function drawPlacedBuilding(draw, x, z, progress) {
    // Accelerate into contact, then bounce just above the ground once.
    const contact = 0.58;
    const fall = Math.min(progress / contact, 1);
    const settle = Math.max(0, (progress - contact) / (1 - contact));
    const lift = 11 * (1 - fall * fall) + 2 * Math.sin(Math.PI * settle) * (1 - settle);
    ctx.save();
    ctx.translate(0, -lift);
    draw(x, z);
    ctx.restore();
    if (settle > 0 && settle < 1) {
      // Two little strokes kick outward from the footprint, below the facade.
      const [px, py] = toScreen(x, z);
      ctx.save();
      ctx.globalAlpha = Math.sin(Math.PI * settle);
      for (const side of [-1, 1]) {
        const edge = px + side * (40 + 7 * settle);
        stroke(
          [
            [edge, py + 8],
            [edge + side * 4, py + 6],
          ],
          "#987261",
          1.6,
        );
        stroke(
          [
            [edge - side, py + 4],
            [edge + side, py + 1],
          ],
          cream,
          1.4,
        );
      }
      ctx.restore();
    }
  }
  sites.forEach(([x, z], i) => {
    const id = choices[i];
    if (!Object.hasOwn(renderers, id)) return;
    const draw = renderers[id];
    if (placement?.index === i && Number.isFinite(placement.progress) && placement.progress < 1) {
      add(x, z, () => drawPlacedBuilding(draw, x, z, Math.max(0, placement.progress)));
    } else {
      add(x, z, () => draw(x, z));
    }
  });
  objects.sort((a, b) => a.depth - b.depth).forEach((o) => o.draw());
  // Each badge sits at the front lip, clear of the chosen building.
  sites.forEach(([x, z], i) => {
    const [a, b] = toScreen(x + 37, z + 37, 1),
      on = i === activeIndex;
    const badge = [
      [-10, -8],
      [7, -8],
      [10, -5],
      [10, 5],
      [7, 8],
      [-7, 8],
      [-10, 5],
    ];
    shape(
      badge.map(([dx, dy]) => [a + dx + 1, b + dy + 2]),
      "#8f8476",
    );
    shape(
      badge.map(([dx, dy]) => [a + dx, b + dy]),
      on ? lime : ink,
      ink,
      1.5,
    );
    ctx.font = "bold 11px monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = on ? ink : cream;
    ctx.fillText(["A", "B", "C"][i], a, b + 0.6);
  });
  ctx.restore();
  return centers;
}
