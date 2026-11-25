"use strict";

// ============================================================
// CNC MACHINECARE
// Frontend: HTML, CSS, JavaScript
// Backend: FastAPI
// Database: SQLite
// Machine Learning: Random Forest
// ============================================================

const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];

const API_BASE = location.origin;

const LABELS = {
    "Type": "Loại sản phẩm",
    "Air temperature [K]": "Nhiệt độ không khí (K)",
    "Process temperature [K]": "Nhiệt độ quá trình (K)",
    "Rotational speed [rpm]": "Tốc độ quay (rpm)",
    "Torque [Nm]": "Mô-men xoắn (Nm)",
    "Tool wear [min]": "Thời gian mòn dao (phút)",
    "temp_diff": "Chênh lệch nhiệt độ (K)",
    "power": "Công suất tính toán (W)"
};

const RISK_TEXT = {
    Normal: "Bình thường",
    Warning: "Cảnh báo",
    Danger: "Nguy cơ cao"
};

const PRIORITY_TEXT = {
    high: "Cao",
    medium: "Trung bình",
    low: "Thấp"
};

const TASK_TEXT = {
    pending: "Chưa thực hiện",
    doing: "Đang thực hiện",
    done: "Đã hoàn thành",
    cancelled: "Đã hủy"
};

const DEVICE_TEXT = {
    active: "Đang hoạt động",
    paused: "Tạm dừng"
};

const CSV_COLUMNS = [
    "Machine_ID",
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]"
];

const INPUT_KEYS = [
    "air_temperature",
    "process_temperature",
    "rotational_speed",
    "torque",
    "tool_wear"
];

let toastTimeout;
let activeTab = "check";
let activeMode = "manual";
let selectedDeviceId = "";
let calendarCursor = new Date();

calendarCursor.setDate(1);

let chosenDay = "";
let pendingBatch = [];
let batchResults = [];

// ============================================================
// 1. CÁC HÀM TIỆN ÍCH
// ============================================================

function textSafe(value) {
    return String(value ?? "").replace(
        /[&<>"']/g,
        ch => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[ch]
    );
}

function number(value, digits = 2) {
    return Number(value).toLocaleString("vi-VN", {
        maximumFractionDigits: digits
    });
}

function pct(value) {
    return `${(Number(value || 0) * 100).toFixed(1)}%`;
}

function today(offset = 0) {
    const d = new Date();

    d.setDate(d.getDate() + offset);

    return [
        d.getFullYear(),
        String(d.getMonth() + 1).padStart(2, "0"),
        String(d.getDate()).padStart(2, "0")
    ].join("-");
}

function timeISO(offsetDays = 0, hour = 9) {
    const d = new Date(
        `${today(offsetDays)}T${String(hour).padStart(2, "0")}:20:00`
    );

    return d.toISOString();
}

function dateView(date) {
    return date
        ? new Date(`${date}T00:00:00`).toLocaleDateString("vi-VN")
        : "—";
}

function timeView(iso) {
    return iso
        ? new Date(iso).toLocaleString("vi-VN")
        : "—";
}

function uid() {
    return `${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

function showToast(message) {
    const toast = $("#toast");

    toast.textContent = message;
    toast.classList.add("show");

    clearTimeout(toastTimeout);

    toastTimeout = setTimeout(() => {
        toast.classList.remove("show");
    }, 4300);
}

function badge(level) {
    return `
        <span class="risk-badge ${level || "NA"}">
            ${textSafe(RISK_TEXT[level] || "Chưa kiểm tra")}
        </span>
    `;
}

function deviceBadge(status) {
    return `
        <span class="state-badge ${status}">
            ${textSafe(DEVICE_TEXT[status] || status)}
        </span>
    `;
}

function priorityBadge(value) {
    const colors = {
        high: "attention",
        medium: "paused",
        low: "active"
    };

    return `
        <span class="state-badge ${colors[value] || "pending"}">
            ${textSafe(PRIORITY_TEXT[value] || value)}
        </span>
    `;
}

function taskBadge(status) {
    return `
        <span class="state-badge ${status}">
            ${textSafe(TASK_TEXT[status] || status)}
        </span>
    `;
}

function scoreOf(record) {
    return Number(
        record?.result?.failure_prediction?.failure_probability ?? 0
    );
}

function riskOf(record) {
    return record?.result?.risk_assessment?.risk_level || null;
}

function failureOf(record) {
    return Number(
        record?.result?.failure_prediction?.prediction
    ) === 1;
}

function checkSource(record) {
    return `
        <span class="state-badge active">
            ${
                record.source === "batch"
                    ? "API hàng loạt"
                    : "API thủ công"
            }
        </span>
    `;
}

// ============================================================
// 2. KẾT NỐI API VÀ SQLITE
// ============================================================

// SQLite là nguồn dữ liệu chính.
// Không sử dụng LocalStorage.
// db chỉ là bản sao dữ liệu để hiển thị giao diện.

let db = {
    devices: [],
    inspections: [],
    tasks: []
};

const statusToAPI = {
    pending: "pending",
    doing: "in_progress",
    done: "completed",
    cancelled: "cancelled"
};

const statusFromAPI = {
    pending: "pending",
    in_progress: "doing",
    completed: "done",
    cancelled: "cancelled"
};

async function api(path, method = "GET", body) {
    const options = {
        method,
        cache: "no-store"
    };

    if (body instanceof FormData) {
        options.body = body;
    } else if (body !== undefined) {
        options.headers = {
            "Content-Type": "application/json"
        };

        options.body = JSON.stringify(body);
    }

    let response;

    try {
        response = await fetch(
            API_BASE + path,
            options
        );
    } catch {
        throw new Error(
            "Không kết nối được Backend."
        );
    }

    const data = await response.json().catch(() => null);

    if (!response.ok) {
        throw new Error(
            typeof data?.detail === "string"
                ? data.detail
                : JSON.stringify(
                    data?.detail || `HTTP ${response.status}`
                )
        );
    }

    return data;
}

// ============================================================
// 3. LẤY DỮ LIỆU CÓ PHÂN TRANG
// ============================================================

async function allPages(path, key, offsetKey) {
    const rows = [];

    let offset = 0;

    while (true) {
        const page = await api(
            `${path}?limit=100&${offsetKey}=${offset}`
        );

        const items = page[key];

        rows.push(...items);

        offset += items.length;

        if (
            !items.length ||
            offset >= page.total
        ) {
            return rows;
        }
    }
}

function utcDate(s) {
    if (!s) {
        return "";
    }

    const value = String(s).replace(" ", "T");

    return new Date(
        /(?:Z|[+-]\d\d:\d\d)$/.test(value)
            ? value
            : value + "Z"
    ).toISOString();
}

// ============================================================
// 4. CHUẨN HÓA DỮ LIỆU BACKEND
// ============================================================

function mapInspection(x) {
    return {
        id: String(x.id),

        machineId:
            x.machine_code || "Không liên kết",

        Type: x.type,

        createdAt: utcDate(x.created_at),

        source: x.source,

        demo: false,

        result: {
            failure_prediction: {
                failure_probability:
                    x.failure_probability,

                prediction:
                    x.predicted_class,

                binary_threshold:
                    x.binary_threshold
            },

            risk_assessment: {
                risk_level: x.risk_level
            },

            parameter_monitoring:
                x.parameter_monitoring || [],

            shap_explanation:
                x.shap_explanation || {
                    contributions: []
                },

            inspection_recommendation:
                x.inspection_recommendation || {
                    recommendations: []
                }
        }
    };
}

function deviceByCode(code) {
    const dev = db.devices.find(
        d => d.id === code
    );

    if (!dev) {
        throw new Error(
            `Mã máy ${code} chưa đăng ký. Hãy thêm thiết bị trước.`
        );
    }

    return dev;
}
// ============================================================
// TỰ ĐỘNG ĐĂNG KÝ THIẾT BỊ KHI KIỂM TRA HÀNG LOẠT
// ============================================================

async function registerBatchDevices(machines) {

    const registeredMachines = await allPages(
        "/machines",
        "machines",
        "skip"
    );

    const machineMap = new Map(
        registeredMachines.map(m => [
            m.machine_code,
            m.id
        ])
    );

    const uniqueCodes = [
        ...new Set(
            machines.map(m => m.machineId.trim())
        )
    ];

    const missingCodes = uniqueCodes.filter(
        code => !machineMap.has(code)
    );

    if (missingCodes.length > 0) {

        const accepted = confirm(

            `Phát hiện ${missingCodes.length} máy chưa đăng ký.\n\n` +

            `M có muốn thêm các máy này vào hệ thống ` +

            `và tiếp tục kiểm tra không?`

        );

        if (!accepted) {

            throw new Error(
                "Đã hủy kiểm tra hàng loạt."
            );

        }

        for (let i = 0; i < missingCodes.length; i++) {

            const code = missingCodes[i];

            $("#batchProgress").textContent =

                `Đang đăng ký thiết bị ` +

                `${i + 1}/${missingCodes.length}...`;

            const response = await api(

                "/machines",

                "POST",

                {
                    machine_code: code,

                    machine_name: "Máy phay " + code,

                    is_active: true
                }

            );

            machineMap.set(
                code,
                response.machine.id
            );

        }

    }

    return machineMap;

}

// ============================================================
// 5. ĐỒNG BỘ DỮ LIỆU TỪ BACKEND
// ============================================================

let refreshVersion = 0;

async function refreshData() {
    const version = ++refreshVersion;

    try {
        const [
            machines,
            inspections,
            tasks
        ] = await Promise.all([

            allPages(
                "/machines",
                "machines",
                "skip"
            ),

            allPages(
                "/inspections",
                "items",
                "offset"
            ),

            allPages(
                "/maintenance",
                "items",
                "offset"
            )

        ]);

        if (version !== refreshVersion) {
            return false;
        }

        db = {
            devices: machines.map(m => ({
                id: m.machine_code,
                backendId: m.id,
                name: m.machine_name,

                status: m.is_active
                    ? "active"
                    : "paused",

                demo: false
            })),

            inspections: inspections.map(
                mapInspection
            ),

            tasks: tasks.map(t => ({
                id: String(t.id),
                machineId: t.machine_code,
                title: t.maintenance_title,
                date: t.scheduled_date,
                assignee: t.assignee || "",
                priority: t.priority || "medium",
                status: statusFromAPI[t.status],
                demo: false
            }))
        };

        if (
            !db.devices.some(
                d => d.id === selectedDeviceId
            )
        ) {
            selectedDeviceId =
                db.devices[0]?.id || "";
        }

        $("#machineCodes").innerHTML =
            db.devices.map(d => `
                <option value="${textSafe(d.id)}">
                    ${textSafe(d.name)}
                </option>
            `).join("");

        $("#connectionStatus").textContent =
            "Đã kết nối FastAPI và SQLite – dữ liệu hệ thống, không phải giám sát thời gian thực.";

        return true;

    } catch (e) {
        if (version !== refreshVersion) {
            return false;
        }

        $("#connectionStatus").textContent =
            "Lỗi đồng bộ dữ liệu: " + e.message;

        showToast(e.message);

        return false;
    }
}

function renderCurrent() {
    if (activeTab === "home") {
        renderHome();
    }

    if (activeTab === "devices") {
        renderDevices();
    }

    if (activeTab === "schedule") {
        renderSchedule();
    }

    if (activeTab === "reports") {
        renderReports();
    }
}

function latestByMachine() {
    const map = new Map();

    [...db.inspections]
        .sort(
            (a, b) =>
                b.createdAt.localeCompare(a.createdAt)
        )
        .forEach(item => {
            if (!map.has(item.machineId)) {
                map.set(item.machineId, item);
            }
        });

    return map;
}

// ============================================================
// 6. VẼ THẺ THỐNG KÊ
// ============================================================

function renderKpis(target, list) {
    $(target).innerHTML = list.map(x => `
        <div class="kpi-card ${x.color || ""}">

            <div class="kpi-icon">
                ${x.icon}
            </div>

            <div>
                <div class="kpi-label">
                    ${textSafe(x.label)}
                </div>

                <span class="kpi-value">
                    ${textSafe(x.value)}
                </span>

                ${
                    x.sub
                        ? `<small>${textSafe(x.sub)}</small>`
                        : ""
                }
            </div>

        </div>
    `).join("");
}

// ============================================================
// 7. BIỂU ĐỒ TRÒN
// ============================================================

function renderDonut(target, values, centerLabel) {
    const total = values.reduce(
        (a, x) => a + x.n,
        0
    );

    let percentAt = 0;

    const parts = values.map(x => {
        const from = percentAt;

        percentAt += total
            ? x.n / total * 100
            : 0;

        return `${x.color} ${from}% ${percentAt}%`;
    });

    const bg = total
        ? `conic-gradient(${parts.join(",")})`
        : "#e6edf6";

    $(target).innerHTML = `
        <div class="donut" style="background:${bg}">

            <div class="donut-center">
                <b>${total}</b>
                <span>${textSafe(centerLabel)}</span>
            </div>

        </div>

        <div class="donut-legend">

            ${values.map(x => `
                <div>
                    <span>
                        <i
                            class="legend-dot"
                            style="background:${x.color}">
                        </i>

                        ${textSafe(x.label)}
                    </span>

                    <b>
                        ${x.n}
                        (${total
                            ? (x.n / total * 100).toFixed(1)
                            : "0"}%)
                    </b>
                </div>
            `).join("")}

        </div>
    `;
}

// ============================================================
// 8. BIỂU ĐỒ ĐƯỜNG
// ============================================================

function renderTrend(target, records) {
    if (!records.length) {
        $(target).innerHTML = `
            <div class="empty-state">
                Chưa có dữ liệu kiểm tra để vẽ biểu đồ.
            </div>
        `;

        return;
    }

    const groups = new Map();

    [...records]
        .sort(
            (a, b) =>
                a.createdAt.localeCompare(b.createdAt)
        )
        .forEach(r => {
            const key = r.createdAt.slice(0, 10);

            const values = groups.get(key) || [];

            values.push(scoreOf(r) * 100);

            groups.set(key, values);
        });

    const data = [...groups]
        .slice(-12)
        .map(([date, items]) => ({
            date,

            y: items.reduce(
                (a, b) => a + b,
                0
            ) / items.length
        }));

    const left = 42;
    const right = 650;
    const top = 18;
    const bottom = 182;

    const points = data.map((d, i) => ({
        ...d,

        score: d.y,

        x: data.length === 1
            ? (left + right) / 2
            : left + i * (right - left) / (data.length - 1),

        y: bottom - d.y / 100 * (bottom - top)
    }));

    const polyline = points
        .map(p => `${p.x},${p.y}`)
        .join(" ");

    const area = `
        ${left},${bottom}
        ${polyline}
        ${right},${bottom}
    `;

    $(target).innerHTML = `
        <svg
            viewBox="0 0 680 220"
            role="img"
            aria-label="Biểu đồ điểm mô hình (%) qua thời gian">

            ${
                [0, 25, 50, 75, 100].map(v => {
                    const y =
                        bottom - v / 100 * (bottom - top);

                    return `
                        <line
                            x1="${left}"
                            y1="${y}"
                            x2="${right}"
                            y2="${y}"
                            stroke="#dce8f7">
                        </line>

                        <text
                            x="8"
                            y="${y + 4}"
                            fill="#59718f"
                            font-size="12">
                            ${v}%
                        </text>
                    `;
                }).join("")
            }

            <polygon
                points="${area}"
                fill="#d9ecff"
                opacity=".85">
            </polygon>

            <polyline
                points="${polyline}"
                stroke="#0869db"
                stroke-width="3"
                fill="none">
            </polyline>

            ${
                points.map(p => `
                    <circle
                        cx="${p.x}"
                        cy="${p.y}"
                        r="4"
                        fill="#fff"
                        stroke="#0869db"
                        stroke-width="3">

                        <title>
                            ${textSafe(p.date)}:
                            ${p.score.toFixed(1)}%
                        </title>
                    </circle>

                    <text
                        x="${p.x}"
                        y="210"
                        text-anchor="middle"
                        fill="#5d7190"
                        font-size="11">

                        ${textSafe(p.date.slice(5))}

                    </text>
                `).join("")
            }

        </svg>
    `;
}

// ============================================================
// 9. CHUYỂN TAB
// ============================================================

function switchTab(tab) {
    activeTab = tab;

    $$(".page-view").forEach(section => {
        section.hidden =
            section.id !== `tab-${tab}`;
    });

    $$(".nav-link").forEach(button => {
        const selected =
            button.dataset.tab === tab;

        button.classList.toggle(
            "active",
            selected
        );

        button.setAttribute(
            "aria-current",
            selected ? "page" : "false"
        );
    });

    if (tab === "home") {
        renderHome();
    }

    if (tab === "schedule") {
        renderSchedule();
    }

    if (tab === "devices") {
        renderDevices();
    }

    if (tab === "reports") {
        renderReports();
    }

    refreshData().then(renderCurrent);

    window.scrollTo({
        top: 0,
        behavior: "instant"
    });
}

$$(".nav-link").forEach(button => {
    button.addEventListener("click", () => {
        switchTab(button.dataset.tab);
    });
});

document.addEventListener("click", event => {
    const goto = event.target.closest("[data-go]");

    if (goto) {
        switchTab(goto.dataset.go);
    }
});

// ============================================================
// 10. CHUYỂN CHẾ ĐỘ KIỂM TRA
// ============================================================

function switchMode(mode) {
    activeMode = mode;

    $("#manualPane").hidden = mode !== "manual";

    $("#batchPane").hidden = mode !== "batch";

    $("#modeManual").classList.toggle(
        "selected",
        mode === "manual"
    );

    $("#modeBatch").classList.toggle(
        "selected",
        mode === "batch"
    );

    $("#modeManual").setAttribute(
        "aria-selected",
        String(mode === "manual")
    );

    $("#modeBatch").setAttribute(
        "aria-selected",
        String(mode === "batch")
    );
}

$("#modeManual").addEventListener("click", () => {
    switchMode("manual");
});

$("#modeBatch").addEventListener("click", () => {
    switchMode("batch");
});

$("#noticeBtn").addEventListener("click", () => {
    showToast(
        "Xem các máy cần chú ý tại Trang chủ hoặc Thiết bị."
    );
});

$("#helpBtn").addEventListener("click", () => {
    showToast(
        "Kiểm tra CNC: nhập 6 thông số hoặc tải Excel/CSV. " +
        "Dữ liệu được lưu trong SQLite."
    );
});

$("#accountBtn").addEventListener("click", () => {
    showToast(
        "Hệ thống chưa có chức năng đăng nhập tài khoản."
    );
});

// ============================================================
// 11. TAB TRANG CHỦ
// ============================================================

function renderHome() {
    const last = latestByMachine();

    const buckets = {
        Normal: 0,
        Warning: 0,
        Danger: 0
    };

    db.devices.forEach(d => {
        const item = last.get(d.id);

        if (item) {
            buckets[riskOf(item)]++;
        }
    });

    renderKpis("#homeKpis", [
        {
            label: "Tổng số máy",
            value: db.devices.length,
            icon: "▥"
        },

        {
            label: "Máy bình thường",
            value: buckets.Normal,
            color: "green",
            icon: "✓"
        },

        {
            label: "Máy cảnh báo",
            value: buckets.Warning,
            color: "amber",
            icon: "⚠"
        },

        {
            label: "Máy nguy cơ cao",
            value: buckets.Danger,
            color: "red",
            icon: "♧"
        }
    ]);

    renderDonut("#homeDonut", [
        {
            label: "Bình thường",
            n: buckets.Normal,
            color: "#18a45e"
        },

        {
            label: "Cảnh báo",
            n: buckets.Warning,
            color: "#ffb42c"
        },

        {
            label: "Nguy cơ cao",
            n: buckets.Danger,
            color: "#eb4b57"
        }

    ], "máy đã kiểm tra");

    renderTrend(
        "#homeTrend",
        db.inspections.slice(0, 100)
    );

    const recent = [...db.inspections]
        .sort(
            (a, b) =>
                b.createdAt.localeCompare(a.createdAt)
        )
        .slice(0, 6);

    $("#homeRecent").innerHTML = recent.map(r => `
        <tr>

            <td>${timeView(r.createdAt)}</td>

            <td>
                <b>${textSafe(r.machineId)}</b>
            </td>

            <td>${pct(scoreOf(r))}</td>

            <td>${badge(riskOf(r))}</td>

            <td>${checkSource(r)}</td>

        </tr>
    `).join("") || `
        <tr>
            <td colspan="5" class="empty-cell">
                Chưa có lượt kiểm tra.
            </td>
        </tr>
    `;

    const attention = [...last.values()]

        .filter(r =>
            db.devices.some(d => d.id === r.machineId)
        )

        .filter(r =>
            ["Danger", "Warning"].includes(riskOf(r))
        )

        .sort(
            (a, b) => scoreOf(b) - scoreOf(a)
        )

        .slice(0, 5);

    $("#homeAlerts").innerHTML = attention.map(r => `
        <div class="alert-item ${
            riskOf(r) === "Warning"
                ? "warning"
                : ""
        }">

            <div>

                <b>
                    ${textSafe(r.machineId)}
                    —
                    ${textSafe(RISK_TEXT[riskOf(r)])}
                </b>

                <small>
                    Điểm mô hình: ${pct(scoreOf(r))}
                    ·
                    ${r.demo ? "Minh họa" : "API thật"}
                </small>

            </div>

            <button
                data-open-inspection="${textSafe(r.id)}">
                Xem
            </button>

        </div>
    `).join("") || `
        <div class="empty-state">
            Không có cảnh báo trong dữ liệu đã lưu.
        </div>
    `;
}

// ============================================================
// 12. KẾT NỐI API DỰ ĐOÁN
// ============================================================

// ============================================================
// KIỂM TRA MÁY CNC VÀ TỰ ĐỘNG ĐĂNG KÝ THIẾT BỊ MỚI
// ============================================================

async function predict(machine) {

    // 1. Lấy ID máy từ bảng thông số đầu vào

    const code = String(machine.machineId).trim();

    if (!code) {
        throw new Error("ID máy không được để trống.");
    }

    // 2. Lấy danh sách thiết bị từ Database

    const machines = await allPages(
        "/machines",
        "machines",
        "skip"
    );

    // 3. Kiểm tra ID máy đã tồn tại hay chưa

    let device = machines.find(
        m => m.machine_code === code
    );

    // 4. Nếu máy chưa tồn tại thì tự động đăng ký

    if (!device) {

        try {

            const response = await api(
                "/machines",
                "POST",
                {
                    machine_code: code,

                    machine_name: "Máy phay " + code,

                    is_active: true
                }
            );

            device = response.machine;

        } catch (error) {

            // Kiểm tra lại nếu ID vừa được đăng ký
            // bởi một yêu cầu khác

            const updatedMachines = await allPages(
                "/machines",
                "machines",
                "skip"
            );

            device = updatedMachines.find(
                m => m.machine_code === code
            );

            if (!device) {
                throw error;
            }
        }
    }

    // 5. Kiểm tra thông tin thiết bị

    if (!device || !device.id) {

        throw new Error(
            "Không lấy được thông tin thiết bị."
        );
    }

    // 6. Chuẩn bị dữ liệu gửi đến Backend

    const payload = {

        machine_id: device.id,

        Type: machine.Type

    };

    // 7. Thêm các thông số vận hành

    INPUT_KEYS.forEach(key => {

        payload[key] = machine[key];

    });

    // 8. Gọi API dự đoán Random Forest

    const result = await api(
        "/predict",
        "POST",
        payload
    );

    // 9. Chọn thiết bị vừa kiểm tra

    selectedDeviceId = code;

    // 10. Trả kết quả về Frontend

    return result;
}

// ============================================================
// 13. KIỂM TRA DỮ LIỆU ĐẦU VÀO
// ============================================================

function validateInput(obj, prefix = "") {
    if (
        !obj.machineId ||
        !obj.machineId.trim()
    ) {
        throw new Error(
            `${prefix}Thiếu ID máy.`
        );
    }

    if (!["L", "M", "H"].includes(obj.Type)) {
        throw new Error(
            `${prefix}Type phải là L, M hoặc H.`
        );
    }

    INPUT_KEYS.forEach(key => {
        const x = Number(obj[key]);

        const invalid =
            !Number.isFinite(x) ||
            (
                key.includes("temperature")
                    ? x <= 0
                    : x < 0
            );

        if (invalid) {
            throw new Error(
                `${prefix}${key} không hợp lệ.`
            );
        }
    });

    return obj;
}

// ============================================================
// 14. TRUY XUẤT KẾT QUẢ KIỂM TRA TỪ SQLITE
// ============================================================

async function recordInspection(machine, result) {
    return mapInspection(
        await api(
            `/inspections/${result.inspection_id}`
        )
    );
}

// ============================================================
// 15. HIỂN THỊ KẾT QUẢ RANDOM FOREST
// ============================================================

function resultHTML(record) {
    const obj = record.result;

    const r = riskOf(record);

    const score = scoreOf(record);

    const failure = failureOf(record);

    const monitor = Array.isArray(
        obj.parameter_monitoring
    )
        ? obj.parameter_monitoring
        : [];

    const contrib = [
        ...(obj.shap_explanation?.contributions || [])
    ]

        .sort(
            (a, b) =>
                Math.abs(Number(b.SHAP_Value)) -
                Math.abs(Number(a.SHAP_Value))
        )

        .slice(0, 8);

    const maxImpact = Math.max(
        0.001,

        ...contrib.map(
            x => Math.abs(Number(x.SHAP_Value))
        )
    );

    const checks =
        obj.inspection_recommendation?.recommendations || [];

    const advice =
        obj.inspection_recommendation?.general_action ||
        "Tiếp tục giám sát và kiểm tra theo quy trình phù hợp.";

    return `
        <div class="result-container">

            <!-- KẾT QUẢ DỰ ĐOÁN -->

            <div class="prediction-card ${r}">

                <div class="prediction-main">

                    <span class="prediction-symbol">
                        ${r === "Normal" ? "✓" : "⚠"}
                    </span>

                    <div>

                        <small>
                            Dự đoán hư hỏng

                            ${
                                record.demo
                                    ? '<span class="source-tag">Minh họa</span>'
                                    : ""
                            }
                        </small>

                        <h3>
                            ${
                                failure
                                    ? "Có nguy cơ hư hỏng"
                                    : "Chưa có nguy cơ hư hỏng"
                            }
                        </h3>

                        <p>
                            Điểm mô hình: ${pct(score)}
                            · ${textSafe(record.machineId)}
                        </p>

                    </div>

                </div>

                <div class="prediction-level">
                    <b>Mức rủi ro</b>
                    ${badge(r)}
                </div>

                <div class="prediction-advice">
                    ${textSafe(advice)}
                </div>

            </div>

            <!-- GIÁM SÁT P5–P95 -->

            <div class="result-section">

                <h3>
                    ▦ Giám sát thông số theo P5–P95
                </h3>

                <div class="table-wrap">

                    <table>

                        <thead>
                            <tr>
                                <th>Thông số</th>
                                <th>Giá trị máy</th>
                                <th>P5</th>
                                <th>P95</th>
                                <th>Trạng thái</th>
                            </tr>
                        </thead>

                        <tbody>

                            ${
                                monitor.map(m => {

                                    const ok =
                                        m["Trạng thái"] ===
                                        "Trong khoảng tham chiếu";

                                    return `
                                        <tr class="${
                                            ok
                                                ? ""
                                                : "abnormal-row"
                                        }">

                                            <td>
                                                ${
                                                    textSafe(
                                                        LABELS[m["Thông số"]] ||
                                                        m["Thông số"]
                                                    )
                                                }
                                            </td>

                                            <td>
                                                ${number(m["Giá trị máy"])}
                                            </td>

                                            <td>
                                                ${number(m.P5)}
                                            </td>

                                            <td>
                                                ${number(m.P95)}
                                            </td>

                                            <td class="${
                                                ok
                                                    ? "ok-text"
                                                    : "bad-text"
                                            }">

                                                ${
                                                    ok
                                                        ? "✓ Trong tham chiếu"
                                                        : "⚠ " +
                                                            textSafe(
                                                                m["Trạng thái"]
                                                            )
                                                }

                                            </td>

                                        </tr>
                                    `;

                                }).join("") || `
                                    <tr>
                                        <td
                                            colspan="5"
                                            class="empty-cell">

                                            Không có dữ liệu giám sát chi tiết.

                                        </td>
                                    </tr>
                                `
                            }

                        </tbody>

                    </table>

                </div>

            </div>

            <!-- SHAP VÀ KHUYẾN NGHỊ -->

            <div class="result-bottom">

                <div class="result-section">

                    <h3>
                        ⌁ Giải thích dự đoán (SHAP)
                    </h3>

                    <p class="muted">
                        Dương: tăng điểm dự đoán;
                        âm: giảm điểm dự đoán.
                    </p>

                    ${
                        contrib.map(c => {
                            const n = Number(c.SHAP_Value);

                            const width = (
                                Math.abs(n) / maxImpact * 100
                            ).toFixed(1);

                            return `
                                <div class="shap-row">

                                    <span class="shap-name">

                                        ${
                                            textSafe(
                                                LABELS[c.Feature] ||
                                                c.Feature
                                            )
                                        }

                                    </span>

                                    <div class="shap-track">

                                        <div
                                            class="shap-fill ${
                                                n < 0
                                                    ? "negative"
                                                    : ""
                                            }"
                                            style="width:${width}%">

                                        </div>

                                    </div>

                                    <b>
                                        ${n >= 0 ? "+" : ""}${n.toFixed(3)}
                                    </b>

                                </div>
                            `;

                        }).join("") || `
                            <p class="muted">
                                Không có dữ liệu SHAP.
                            </p>
                        `
                    }

                </div>

                <div class="result-section">

                    <h3>
                        ⚒ Khuyến nghị kiểm tra
                    </h3>

                    <div class="recommend-box">

                        <b>${textSafe(advice)}</b>

                        <ul>

                            ${
                                checks.map(c => `
                                    <li>
                                        ${
                                            textSafe(
                                                c["Khuyến nghị kiểm tra"] || ""
                                            )
                                        }
                                    </li>
                                `).join("") || `
                                    <li>
                                        Không có khuyến nghị riêng cho thông số
                                        nằm ngoài P5–P95.
                                    </li>
                                `
                            }

                        </ul>

                    </div>

                </div>

            </div>

        </div>
    `;
}

// ============================================================
// 16. VÔ HIỆU HÓA CON LĂN CHUỘT TRONG Ô NHẬP SỐ
// ============================================================

$$("#manualForm input[type='number']").forEach(input => {

    input.addEventListener("wheel", () => {

        if (document.activeElement === input) {
            input.blur();
        }

    }, {
        passive: true
    });

});

// ============================================================
// KIỂM TRA THỦ CÔNG MỘT MÁY CNC
// TỰ ĐỘNG ĐĂNG KÝ NẾU ID MÁY CHƯA TỒN TẠI
// ============================================================

$("#manualForm").addEventListener("submit", async event => {

    event.preventDefault();

    const form = event.currentTarget;

    const btn = $("#manualSubmit");

    if (btn.disabled || !form.reportValidity()) {
        return;
    }

    // 1. Lấy dữ liệu từ bảng thông số đầu vào

    const raw = Object.fromEntries(
        new FormData(form)
    );

    const code = String(raw.machineId ?? "").trim();

    const machine = {
        machineId: code,
        Type: raw.Type
    };

    INPUT_KEYS.forEach(key => {

        machine[key] =
            String(raw[key] ?? "").trim() === ""
                ? NaN
                : Number(raw[key]);

    });

    // 2. Kiểm tra tính hợp lệ của dữ liệu

    try {

        validateInput(machine);

    } catch (error) {

        showToast(error.message);

        return;

    }

    btn.disabled = true;

    btn.textContent = "Đang xử lý...";

    console.info(
        "[MachineCare] Manual auto-register V2",
        code
    );

    try {

        // 3. Lấy danh sách máy từ Database

        let machines = await allPages(
            "/machines",
            "machines",
            "skip"
        );

        // 4. Tìm ID máy trong Database

        let device = machines.find(
            m => m.machine_code === code
        );

        // 5. Nếu máy chưa tồn tại,
        // tự động đăng ký thiết bị mới

        if (!device) {

            btn.textContent = "Đang đăng ký máy...";

            try {

                const response = await api(

                    "/machines",

                    "POST",

                    {
                        machine_code: code,

                        machine_name: "Máy phay " + code,

                        is_active: true
                    }

                );

                device = response.machine;

            } catch (error) {

                // Kiểm tra lại Database nếu máy
                // vừa được đăng ký bởi yêu cầu khác

                machines = await allPages(
                    "/machines",
                    "machines",
                    "skip"
                );

                device = machines.find(
                    m => m.machine_code === code
                );

                if (!device) {

                    throw error;

                }

            }

        }

        // 6. Kiểm tra ID do Backend trả về

        if (
            !device ||
            !Number.isInteger(device.id) ||
            device.id <= 0
        ) {

            throw new Error(
                "Không lấy được ID thiết bị từ Backend."
            );

        }

        // 7. Chuẩn bị thông số dự đoán

        btn.textContent = "Đang phân tích...";

        const payload = {

            machine_id: device.id,

            Type: machine.Type

        };

        INPUT_KEYS.forEach(key => {

            payload[key] = machine[key];

        });

        // 8. Gọi trực tiếp API Random Forest
        // Không sử dụng deviceByCode()
        // Không sử dụng hàm predict() cũ

        const result = await api(

            "/predict",

            "POST",

            payload

        );

        // 9. Lấy kết quả đã lưu trong SQLite

        const record = await recordInspection(
            machine,
            result
        );

        // 10. Hiển thị kết quả ở bảng bên phải

        $("#manualResult").innerHTML =
            resultHTML(record);

        // 11. Hiển thị thời gian kiểm tra

        $("#manualTimestamp").textContent =
            timeView(record.createdAt);

        // 12. Chọn thiết bị vừa được kiểm tra

        selectedDeviceId = code;

        // 13. Đồng bộ lại Database

        const synced = await refreshData();

        // 14. Cập nhật giao diện

        renderCurrent();

        // 15. Thông báo thành công

        showToast(

            synced

                ? `Đã kiểm tra máy ${code}.`

                : `Đã kiểm tra máy ${code}, nhưng chưa đồng bộ danh sách.`

        );

    } catch (error) {

        showToast(error.message);

    } finally {

        btn.disabled = false;

        btn.innerHTML = "▶ &nbsp; Kiểm tra máy";

    }

});

// ============================================================
// 18. CHUYỂN THIẾT BỊ SANG KIỂM TRA
// ============================================================

function checkDevice(id) {
    const device = db.devices.find(
        d => d.id === id
    );

    if (!device) {
        return;
    }

    $("#manualForm").elements.machineId.value = id;

    switchTab("check");

    switchMode("manual");

    showToast(
        `Đã chọn ${id}. Nhập thông số vận hành hiện tại để kiểm tra.`
    );
}

// ============================================================
// 19. ĐỌC FILE CSV
// ============================================================

function parseCSV(text) {
    const source = text.replace(/^\uFEFF/, "");

    const line = source.split(/\r?\n/, 1)[0] || "";

    const delimiter =
        (line.match(/;/g) || []).length >
        (line.match(/,/g) || []).length
            ? ";"
            : ",";

    const rows = [];

    let row = [];

    let cell = "";

    let quoted = false;

    for (let i = 0; i < source.length; i++) {

        const c = source[i];

        if (c === '"') {

            if (
                quoted &&
                source[i + 1] === '"'
            ) {
                cell += '"';
                i++;

            } else {
                quoted = !quoted;
            }

        } else if (
            c === delimiter &&
            !quoted
        ) {

            row.push(cell);

            cell = "";

        } else if (
            (c === "\n" || c === "\r") &&
            !quoted
        ) {

            if (
                c === "\r" &&
                source[i + 1] === "\n"
            ) {
                i++;
            }

            row.push(cell);

            if (
                row.some(
                    x => String(x).trim()
                )
            ) {
                rows.push(row);
            }

            row = [];

            cell = "";

        } else {

            cell += c;

        }
    }

    if (quoted) {
        throw new Error(
            "File CSV có dấu nháy kép chưa đóng."
        );
    }

    row.push(cell);

    if (
        row.some(
            x => String(x).trim()
        )
    ) {
        rows.push(row);
    }

    return rows;
}

// ============================================================
// 20. CHUẨN HÓA TÊN CỘT CSV / EXCEL
// ============================================================

const columnAliases = {

    machineId: [
        "Machine_ID",
        "Machine ID",
        "ID máy"
    ],

    Type: [
        "Type"
    ],

    air_temperature: [
        "Air temperature [K]",
        "air_temperature"
    ],

    process_temperature: [
        "Process temperature [K]",
        "process_temperature"
    ],

    rotational_speed: [
        "Rotational speed [rpm]",
        "rotational_speed"
    ],

    torque: [
        "Torque [Nm]",
        "torque"
    ],

    tool_wear: [
        "Tool wear [min]",
        "tool_wear"
    ]
};

function cleanHeader(s) {
    return String(s)

        .trim()

        .toLowerCase()

        .replace(/[\s_\[\]().-]/g, "");
}

function rowsToMachines(rows) {
    if (rows.length < 2) {
        throw new Error(
            "File không có dữ liệu máy."
        );
    }

    const headers = rows[0].map(cleanHeader);

    const positions = {};

    Object.entries(columnAliases).forEach(([key, names]) => {

        positions[key] =
            names

                .map(cleanHeader)

                .map(a => headers.indexOf(a))

                .find(x => x >= 0) ?? -1;

    });

    const missing = Object.entries(positions)

        .filter(([, pos]) => pos < 0)

        .map(([key]) => key);

    if (missing.length) {
        throw new Error(
            `File thiếu cột: ${missing.join(", ")}. ` +
            "Hãy tải file mẫu."
        );
    }

    const records = rows

        .slice(1)

        .filter(row =>
            row.some(value =>
                String(value ?? "").trim()
            )
        );

    if (records.length > 100) {
        throw new Error(
            "Giới hạn 100 dòng mỗi lượt " +
            "để tránh quá tải API SHAP."
        );
    }

    return records.map((row, i) => {

        const val = key =>
            String(row[positions[key]] ?? "").trim();

        const obj = {
            machineId: val("machineId"),
            Type: val("Type").toUpperCase()
        };

        INPUT_KEYS.forEach(key => {

            const s = val(key);

            obj[key] = s === ""
                ? NaN
                : Number(s);

        });

        return validateInput(
            obj,
            `Dòng ${i + 2}: `
        );

    });
}

// ============================================================
// 21. ĐỌC FILE CSV / EXCEL
// ============================================================

async function loadFile(file) {

    if ($("#batchFile").disabled) {
        return;
    }

    if (!file) {
        return;
    }

    const ext = file.name

        .split(".")

        .pop()

        .toLowerCase();

    if (!["csv", "xlsx", "xls"].includes(ext)) {

        return showToast(
            "Chỉ nhận CSV, XLSX hoặc XLS."
        );

    }

    try {
        let rows;

        if (ext === "csv") {

            rows = parseCSV(
                await file.text()
            );

        } else {

            if (!window.XLSX) {

                throw new Error(
                    "Thư viện Excel chưa tải được. " +
                    "Hãy kết nối Internet hoặc dùng CSV."
                );

            }

            const book = XLSX.read(
                await file.arrayBuffer(),
                {
                    type: "array"
                }
            );

            rows = XLSX.utils.sheet_to_json(

                book.Sheets[book.SheetNames[0]],

                {
                    header: 1,
                    defval: "",
                    raw: false
                }

            );
        }

        pendingBatch = rowsToMachines(rows);

        batchResults = [];

        renderBatch();

        $("#fileMessage").hidden = false;

        $("#fileMessage").textContent =
            `Đã tải ${file.name}: ${pendingBatch.length} dòng hợp lệ. ` +
            "Nhấn “Kiểm tra các máy trong file” để gọi Random Forest.";

        $("#batchSubmit").disabled = false;

        $("#batchProgress").textContent = "";

        showToast(
            `Đã đọc ${pendingBatch.length} máy.`
        );

    } catch (error) {

        pendingBatch = [];

        $("#batchSubmit").disabled = true;

        showToast(error.message);

    }
}

// ============================================================
// 22. SỰ KIỆN CHỌN FILE
// ============================================================

$("#pickFile").addEventListener("click", e => {

    e.stopPropagation();

    $("#batchFile").click();

});

$("#dropZone").addEventListener("click", () => {

    $("#batchFile").click();

});

$("#dropZone").addEventListener("keydown", e => {

    if (
        e.key === "Enter" ||
        e.key === " "
    ) {

        e.preventDefault();

        $("#batchFile").click();

    }

});

$("#batchFile").addEventListener("change", e => {

    loadFile(e.target.files[0]);

});

$("#dropZone").addEventListener("dragover", e => {

    e.preventDefault();

    e.currentTarget.classList.add("over");

});

$("#dropZone").addEventListener("dragleave", e => {

    e.currentTarget.classList.remove("over");

});

$("#dropZone").addEventListener("drop", e => {

    e.preventDefault();

    e.currentTarget.classList.remove("over");

    loadFile(e.dataTransfer.files[0]);

});

// ============================================================
// 23. HIỂN THỊ KẾT QUẢ KIỂM TRA NHIỀU MÁY
// ============================================================

function renderBatch() {

    $("#batchCount").textContent =
        batchResults.length;

    $("#exportBatch").disabled =
        !batchResults.length;

    $("#batchRows").innerHTML = batchResults.map(row => {

        const ok = !!row.record;

        const score = ok
            ? pct(scoreOf(row.record))
            : "—";

        const level = ok
            ? badge(riskOf(row.record))
            : "—";

        const prediction = ok
            ? (
                failureOf(row.record)
                    ? "Có nguy cơ hư hỏng"
                    : "Chưa có nguy cơ"
            )
            : textSafe(row.error);

        return `
            <tr>

                <td>
                    <b>${textSafe(row.machineId)}</b>
                </td>

                <td>
                    ${textSafe(row.Type)}
                </td>

                <td>
                    ${score}
                </td>

                <td>
                    ${level}
                </td>

                <td>
                    ${prediction}
                </td>

                <td>
                    ${
                        ok
                            ? `
                                <button
                                    class="icon-btn"
                                    data-open-inspection="${textSafe(row.record.id)}">

                                    ◉ Xem

                                </button>
                            `
                            : "—"
                    }
                </td>

            </tr>
        `;

    }).join("") || `
        <tr>
            <td colspan="6" class="empty-cell">

                Chưa có kết quả. Hãy tải file rồi nhấn kiểm tra.

            </td>
        </tr>
    `;
}

// ============================================================
// 24. KIỂM TRA NHIỀU MÁY QUA API /predict/batch
// ============================================================

$("#batchSubmit").addEventListener("click", async () => {

    if (!pendingBatch.length) {
        return;
    }

    const button = $("#batchSubmit");

    const machines = [...pendingBatch];

    button.disabled = true;

    $("#clearBatch").disabled = true;

    $("#batchFile").disabled = true;

    $("#pickFile").disabled = true;

    try {
        // Đăng ký các thiết bị chưa tồn tại

        const machineMap = await registerBatchDevices(
            machines
        );

        // Chuẩn hóa dữ liệu gửi Backend

        const rows = [

            [
                "machine_id",
                "Type",
                ...INPUT_KEYS
            ],

            ...machines.map(m => [

                machineMap.get(m.machineId.trim()),

                m.Type,

                ...INPUT_KEYS.map(k => m[k])

            ])
        ];

        const form = new FormData();

        form.append(

            "file",

            new Blob(

                [
                    rows.map(r =>
                        r.map(csvCell).join(",")
                    ).join("\n")
                ],

                {
                    type: "text/csv"
                }

            ),

            "machines.csv"

        );

        $("#batchProgress").textContent =
            "Đang kiểm tra...";

        const result = await api(
            "/predict/batch",
            "POST",
            form
        );

        const byRow = new Map(
            result.results.map(r => [
                r.row,
                r
            ])
        );

        const errors = new Map(
            result.errors.map(r => [
                r.row,
                r.error
            ])
        );

        batchResults = machines.map((m, i) => {

            const r = byRow.get(i + 2);

            return r
                ? {

                    machineId: m.machineId,

                    Type: m.Type,

                    record: {

                        id: String(r.inspection_id),

                        machineId: m.machineId,

                        Type: m.Type,

                        source: "batch",

                        result: {

                            failure_prediction: {

                                failure_probability:
                                    r.failure_probability,

                                prediction:
                                    r.prediction

                            },

                            risk_assessment: {

                                risk_level:
                                    r.risk_level

                            }
                        }
                    }

                }
                : {

                    machineId: m.machineId,

                    Type: m.Type,

                    error:
                        errors.get(i + 2) ||
                        "Không có kết quả"

                };

        });

        renderBatch();

        await refreshData();

        batchResults.forEach(row => {

            if (row.record) {

                const stored = db.inspections.find(
                    r => r.id === row.record.id
                );

                if (stored) {
                    row.record = stored;
                }

            }

        });

        renderCurrent();

        $("#batchProgress").textContent =
            `${result.success_count}/${result.total_rows} máy thành công`;

        showToast(
            `Thành công: ${result.success_count}, lỗi: ${result.error_count}.`
        );

    } catch (e) {

        showToast(e.message);

        $("#batchProgress").textContent =
            "Kiểm tra không hoàn tất";

    } finally {

        button.disabled = false;

        $("#clearBatch").disabled = false;

        $("#batchFile").disabled = false;

        $("#pickFile").disabled = false;

    }

});

// ============================================================
// 25. XÓA KẾT QUẢ BATCH TRÊN MÀN HÌNH
// ============================================================

$("#clearBatch").addEventListener("click", () => {

    pendingBatch = [];

    batchResults = [];

    $("#batchFile").value = "";

    $("#fileMessage").hidden = true;

    $("#batchProgress").textContent = "";

    $("#batchSubmit").disabled = true;

    renderBatch();

    showToast(
        "Đã xóa kết quả batch trên màn hình. " +
        "Lịch sử kiểm tra đã lưu vẫn được giữ lại."
    );

});

// ============================================================
// 26. XUẤT FILE CSV
// ============================================================

function csvCell(x) {

    const s = String(x ?? "");

    const safe = /^[=+@]/.test(s)
        ? `'${s}`
        : s;

    return /[,\";\r\n]/.test(safe)
        ? `"${safe.replace(/"/g, '""')}"`
        : safe;
}

function downloadCSV(rows, filename) {

    const csv = "\uFEFF" + rows

        .map(row =>
            row.map(csvCell).join(",")
        )

        .join("\r\n");

    const url = URL.createObjectURL(

        new Blob(

            [csv],

            {
                type: "text/csv;charset=utf-8"
            }

        )

    );

    const a = document.createElement("a");

    a.href = url;

    a.download = filename;

    document.body.append(a);

    a.click();

    a.remove();

    setTimeout(() => {

        URL.revokeObjectURL(url);

    }, 1000);
}

// ============================================================
// 27. TẢI FILE CSV MẪU
// ============================================================

$("#downloadTemplate").addEventListener("click", () => {

    downloadCSV(

        [
            CSV_COLUMNS,

            [
                "CNC-001",
                "M",
                300,
                310,
                1500,
                40,
                120
            ],

            [
                "CNC-002",
                "H",
                302,
                312,
                1300,
                55,
                210
            ]
        ],

        "template.csv"

    );

});

// ============================================================
// XUẤT KẾT QUẢ EXCEL / CSV
// ============================================================

function exportData(
    records,
    filename,
    includeRecommendation = false
) {

    if (!records.length) {

        return showToast(
            "Chưa có dữ liệu để xuất."
        );

    }

    const rows = records.map(item => {

        const record = item.record || item;

        const row = {

            Machine_ID:
                item.machineId,

            Type:
                item.Type,

            Thoi_gian:
                record.createdAt || "",

            Diem_mo_hinh:
                item.error
                    ? ""
                    : scoreOf(record),

            Muc_rui_ro:
                item.error
                    ? ""
                    : RISK_TEXT[riskOf(record)],

            Du_doan:
                item.error
                    ? ""
                    : (
                        failureOf(record)
                            ? "Có nguy cơ hư hỏng"
                            : "Chưa có nguy cơ"
                    ),

            Nguon:
                item.error
                    ? "Lỗi"
                    : record.source === "batch"
                        ? "API hàng loạt"
                        : "API thủ công",

            Loi:
                item.error || ""

        };

        // Chỉ thêm cột khuyến nghị khi xuất báo cáo

        if (includeRecommendation) {

            row["Khuyến nghị kiểm tra"] =
                item.reportRecommendation ||
                "Không có dữ liệu khuyến nghị";

        }

        return row;

    });

    // ========================================================
    // XUẤT FILE EXCEL
    // ========================================================

    if (window.XLSX) {

        const workbook = XLSX.utils.book_new();

        const worksheet = XLSX.utils.json_to_sheet(rows);

        // Điều chỉnh độ rộng các cột Excel

        worksheet["!cols"] = [

            { wch: 18 },   // Machine_ID

            { wch: 10 },   // Type

            { wch: 28 },   // Thoi_gian

            { wch: 18 },   // Diem_mo_hinh

            { wch: 20 },   // Muc_rui_ro

            { wch: 28 },   // Du_doan

            { wch: 20 },   // Nguon

            { wch: 35 }    // Loi

        ];

        // Mở rộng cột khuyến nghị kiểm tra

        if (includeRecommendation) {

            worksheet["!cols"].push({

                wch: 100

            });

        }

        XLSX.utils.book_append_sheet(

            workbook,

            worksheet,

            "Ket qua CNC"

        );

        XLSX.writeFile(

            workbook,

            `${filename}.xlsx`

        );

        showToast(
            "Đã xuất file Excel thành công."
        );

    }

    // ========================================================
    // XUẤT FILE CSV
    // ========================================================

    else {

        const keys = Object.keys(rows[0]);

        downloadCSV(

            [

                keys,

                ...rows.map(row =>
                    keys.map(key => row[key])
                )

            ],

            `${filename}.csv`

        );

        showToast(
            "Đã xuất file CSV thành công."
        );

    }

}

$("#exportBatch").addEventListener("click", () => {

    exportData(

        batchResults,

        "MachineCare_batch"

    );

});

// ============================================================
// 29. TAB THIẾT BỊ - THÔNG TIN CHI TIẾT
// ============================================================

// Không hiển thị khu vực.
// Không hiển thị loại máy.
// Chỉ quản lý máy phay CNC.

function renderDeviceDetails() {

    const dev = db.devices.find(
        d => d.id === selectedDeviceId
    );

    if (!dev) {

        $("#deviceDetail").innerHTML = `
            <div class="empty-state">

                Chọn một máy để xem thông tin.

            </div>
        `;

        return;
    }

    const last = latestByMachine().get(dev.id);

    $("#deviceDetail").innerHTML = `

        <div class="device-content">

            <div class="device-head">

                <div class="device-graphic">
                    ▥
                </div>

                <div>

                    <h3>
                        ${textSafe(dev.id)}
                    </h3>

                    <b>
                        ${textSafe(dev.name)}
                    </b>

                    <p>
                        ${deviceBadge(dev.status)}
                    </p>

                    ${
                        last
                            ? badge(riskOf(last))
                            : badge(null)
                    }

                </div>

            </div>

            <div class="device-facts">

                <div>

                    <span>
                        Kiểm tra gần nhất
                    </span>

                    <b>
                        ${
                            last
                                ? timeView(last.createdAt)
                                : "Chưa có"
                        }
                    </b>

                </div>

                <div>

                    <span>
                        Điểm mô hình
                    </span>

                    <b>
                        ${
                            last
                                ? pct(scoreOf(last))
                                : "—"
                        }
                    </b>

                </div>

                <div>

                    <span>
                        Nguồn
                    </span>

                    <b>
                        ${
                            last
                                ? last.demo
                                    ? "Minh họa"
                                    : "API thật"
                                : "—"
                        }
                    </b>

                </div>

            </div>

            <div class="device-buttons">

                <button
                    class="btn primary"
                    data-check-device="${textSafe(dev.id)}">

                    ▶ Kiểm tra ngay

                </button>

                <button
                    class="btn outline"
                    data-edit-device="${textSafe(dev.id)}">

                    ✎ Sửa

                </button>

                ${
                    last
                        ? `
                            <button
                                class="btn outline"
                                data-open-inspection="${textSafe(last.id)}">

                                Xem lần kiểm tra

                            </button>
                        `
                        : ""
                }

            </div>

        </div>
    `;
}

// ============================================================
// 30. TAB THIẾT BỊ - DANH SÁCH VÀ BỘ LỌC
// ============================================================

// Có bộ lọc rủi ro.
// Có bộ lọc trạng thái.
// Có cột kiểm tra gần nhất.
// Nhấn vào toàn bộ hàng để xem chi tiết.
// Không còn nút tròn xem thiết bị.

function renderDevices() {

    const last = latestByMachine();

    const active = db.devices.filter(
        d => d.status === "active"
    ).length;

    const paused = db.devices.filter(
        d => d.status === "paused"
    ).length;

    renderKpis("#deviceKpis", [

        {
            label: "Tổng số máy",
            value: db.devices.length,
            icon: "▥"
        },

        {
            label: "Đang hoạt động",
            value: active,
            color: "green",
            icon: "▷"
        },

        {
            label: "Tạm dừng",
            value: paused,
            color: "amber",
            icon: "Ⅱ"
        },

        {
            label: "Cần chú ý",

            value: db.devices.filter(
                d =>
                    last.has(d.id) &&
                    ["Warning", "Danger"].includes(
                        riskOf(last.get(d.id))
                    )
            ).length,

            color: "red",

            icon: "⚠"
        }

    ]);

    const q = $("#deviceSearch")

        .value

        .toLowerCase()

        .trim();

    const riskFilter = $("#deviceRiskFilter").value;

    const status = $("#deviceStatusFilter").value;

    const filtered = db.devices.filter(d => {

        const matchesSearch =
            !q ||
            `${d.id} ${d.name}`.toLowerCase().includes(q);

        const item = last.get(d.id);

        const matchesRisk =
            riskFilter === "all" ||
            (
                item &&
                riskOf(item) === riskFilter
            );

        const matchesStatus =
            status === "all" ||
            d.status === status;

        return (
            matchesSearch &&
            matchesRisk &&
            matchesStatus
        );

    });

    $("#deviceCount").textContent =
        filtered.length;

    $("#deviceRows").innerHTML = filtered.map(d => {

        const item = last.get(d.id);

        return `

            <tr
                data-select-device="${textSafe(d.id)}"
                class="device-row ${
                    selectedDeviceId === d.id
                        ? "selected-row"
                        : ""
                }">

                <!-- ID MÁY -->

                <td>

                    <button
                        class="text-link"
                        data-select-device="${textSafe(d.id)}">

                        ${textSafe(d.id)}

                    </button>

                </td>

                <!-- TÊN THIẾT BỊ -->

                <td>

                    ${textSafe(d.name)}

                    ${
                        d.demo
                            ? '<span class="source-tag">Minh họa</span>'
                            : ""
                    }

                </td>

                <!-- TRẠNG THÁI -->

                <td>

                    ${deviceBadge(d.status)}

                </td>

                <!-- RỦI RO -->

                <td>

                    ${
                        item
                            ? badge(riskOf(item))
                            : badge(null)
                    }

                </td>

                <!-- KIỂM TRA GẦN NHẤT -->

                <td>

                    ${
                        item
                            ? new Date(item.createdAt)
                                .toLocaleDateString("vi-VN")
                            : "Chưa kiểm tra"
                    }

                </td>

                <!-- HÀNH ĐỘNG -->

                <td>

                    <div class="table-actions">

                        <button
                            class="icon-btn"
                            data-edit-device="${textSafe(d.id)}"
                            title="Sửa">

                            ✎

                        </button>

                        <button
                            class="icon-btn"
                            data-check-device="${textSafe(d.id)}"
                            title="Kiểm tra">

                            ▶

                        </button>

                    </div>

                </td>

            </tr>

        `;

    }).join("") || `

        <tr>

            <td colspan="6" class="empty-cell">

                Không tìm thấy thiết bị.

            </td>

        </tr>

    `;

    renderDeviceDetails();
}

[
    "#deviceSearch",

    "#deviceRiskFilter",

    "#deviceStatusFilter"

].forEach(selector => {

    $(selector).addEventListener(

        selector === "#deviceSearch"
            ? "input"
            : "change",

        renderDevices

    );

});

// ============================================================
// 31. THÊM / SỬA THIẾT BỊ
// ============================================================

// Biểu mẫu gồm ID máy, tên thiết bị và trạng thái.
// Không có khu vực và loại máy.

function openDeviceForm(id = "") {

    const dev = db.devices.find(
        d => d.id === id
    );

    const editing = !!dev;

    const title = editing
        ? `Sửa thiết bị ${id}`
        : "Thêm thiết bị";

    const value = key =>
        textSafe(dev?.[key] || "");

    openModal(

        title,

        `

            <form id="deviceForm" class="modal-form">

                <label>

                    ID máy

                    <input
                        name="id"
                        value="${value("id")}"
                        ${editing ? "readonly" : ""}
                        placeholder="CNC-009"
                        maxlength="60"
                        required>

                </label>

                <label>

                    Tên thiết bị

                    <input
                        name="name"
                        value="${value("name")}"
                        required>

                </label>

                <label>

                    Trạng thái

                    <select name="status">

                        ${
                            Object.entries(DEVICE_TEXT)
                                .map(([k, t]) => `

                                    <option
                                        value="${k}"
                                        ${dev?.status === k
                                            ? "selected"
                                            : ""}>

                                        ${t}

                                    </option>

                                `).join("")
                        }

                    </select>

                </label>

                <div class="full-col action-row">

                    <button
                        type="submit"
                        class="btn primary">

                        Lưu thiết bị

                    </button>

                    ${
                        editing
                            ? `

                                <button
                                    type="button"
                                    class="btn danger-outline"
                                    data-delete-device="${textSafe(id)}">

                                    Xóa thiết bị

                                </button>

                            `
                            : ""
                    }

                </div>

            </form>

        `

    );
}

$("#addDevice").addEventListener("click", () => {

    openDeviceForm();

});

// ============================================================
// 32. TAB LỊCH BẢO TRÌ - LỊCH THÁNG
// ============================================================

function renderCalendar() {

    const year = calendarCursor.getFullYear();

    const month = calendarCursor.getMonth();

    $("#calendarMonth").textContent =
        `Tháng ${String(month + 1).padStart(2, "0")} năm ${year}`;

    const first = (
        new Date(year, month, 1).getDay() + 6
    ) % 7;

    let html = [

        "T2",
        "T3",
        "T4",
        "T5",
        "T6",
        "T7",
        "CN"

    ].map(s => `

        <div class="calendar-weekday">

            ${s}

        </div>

    `).join("");

    for (let cell = 0; cell < 42; cell++) {

        const d = new Date(

            year,

            month,

            cell - first + 1

        );

        const date = [

            d.getFullYear(),

            String(d.getMonth() + 1).padStart(2, "0"),

            String(d.getDate()).padStart(2, "0")

        ].join("-");

        const tasks = db.tasks.filter(
            t => t.date === date
        );

        const other =
            d.getMonth() !== month
                ? "other"
                : "";

        const isToday =
            date === today()
                ? "today"
                : "";

        const chosen =
            date === chosenDay
                ? "chosen"
                : "";

        html += `

            <button
                class="calendar-day ${other} ${isToday} ${chosen}"
                data-calendar-day="${date}">

                ${d.getDate()}

                <span class="dots">

                    ${
                        tasks.slice(0, 4).map(t => {

                            const color =
                                t.priority === "high"
                                    ? "#ec3645"
                                    : t.priority === "medium"
                                        ? "#f2a71b"
                                        : "#14a65f";

                            return `

                                <i style="background:${color}"></i>

                            `;

                        }).join("")
                    }

                </span>

            </button>

        `;
    }

    $("#calendar").innerHTML = html;
}

// ============================================================
// 33. TAB LỊCH BẢO TRÌ - DANH SÁCH CÔNG VIỆC
// ============================================================

function renderSchedule() {

    renderCalendar();

    const tasks = db.tasks;

    const done = tasks.filter(
        t => t.status === "done"
    ).length;

    $("#taskKpis").innerHTML = [

        [
            "Tổng công việc",
            tasks.length
        ],

        [
            "Đã hoàn thành",
            done
        ],

        [
            "Đang thực hiện",

            tasks.filter(
                t => t.status === "doing"
            ).length
        ],

        [
            "Chưa thực hiện",

            tasks.filter(
                t => t.status === "pending"
            ).length
        ]

    ].map(([label, val]) => `

        <div class="mini-kpi">

            <b>${val}</b>

            <small>${label}</small>

        </div>

    `).join("");

    const upcoming = [...tasks]

        .filter(
            t =>
                !["done", "cancelled"].includes(t.status) &&
                t.date >= today()
        )

        .sort(
            (a, b) =>
                a.date.localeCompare(b.date)
        )

        .slice(0, 4);

    $("#upcomingTasks").innerHTML = upcoming.map(t => `

        <div class="upcoming-item">

            <div class="upcoming-date">

                ${dateView(t.date)}

            </div>

            <div class="upcoming-desc">

                <b>
                    ${textSafe(t.machineId)}
                </b>

                <small>
                    ${textSafe(t.title)}
                </small>

            </div>

            ${priorityBadge(t.priority)}

            <button
                class="icon-btn"
                data-edit-task="${textSafe(t.id)}">

                Sửa

            </button>

        </div>

    `).join("") || `

        <div class="empty-state">

            Không có công việc sắp tới.

        </div>

    `;

    const status = $("#taskStatusFilter").value;

    const priority = $("#taskPriorityFilter").value;

    const filtered = [...tasks]

        .filter(t =>

            (
                status === "all" ||
                t.status === status
            ) &&

            (
                priority === "all" ||
                t.priority === priority
            ) &&

            (
                !chosenDay ||
                t.date === chosenDay
            )

        )

        .sort(
            (a, b) =>
                a.date.localeCompare(b.date)
        );

    $("#taskTable").innerHTML = filtered.map(t => `

        <tr>

            <td>

                <b>
                    ${textSafe(t.machineId)}
                </b>

            </td>

            <td>

                ${textSafe(t.title)}

                ${
                    t.demo
                        ? '<span class="source-tag">Minh họa</span>'
                        : ""
                }

            </td>

            <td>

                ${dateView(t.date)}

            </td>

            <td>

                ${textSafe(t.assignee)}

            </td>

            <td>

                ${priorityBadge(t.priority)}

            </td>

            <td>

                <select
                    class="small-select"
                    data-task-status="${textSafe(t.id)}">

                    ${
                        Object.entries(TASK_TEXT)
                            .map(([k, label]) => `

                                <option
                                    value="${k}"
                                    ${k === t.status
                                        ? "selected"
                                        : ""}>

                                    ${label}

                                </option>

                            `).join("")
                    }

                </select>

            </td>

            <td>

                <div class="table-actions">

                    <button
                        class="icon-btn"
                        data-edit-task="${textSafe(t.id)}">

                        ✎

                    </button>

                    <button
                        class="icon-btn warn"
                        data-delete-task="${textSafe(t.id)}">

                        ✕

                    </button>

                </div>

            </td>

        </tr>

    `).join("") || `

        <tr>

            <td colspan="7" class="empty-cell">

                Không có công việc khớp bộ lọc.

            </td>

        </tr>

    `;
}

// ============================================================
// 34. ĐIỀU KHIỂN LỊCH BẢO TRÌ
// ============================================================

$("#prevMonth").addEventListener("click", () => {

    calendarCursor.setMonth(

        calendarCursor.getMonth() - 1

    );

    chosenDay = "";

    renderSchedule();

});

$("#nextMonth").addEventListener("click", () => {

    calendarCursor.setMonth(

        calendarCursor.getMonth() + 1

    );

    chosenDay = "";

    renderSchedule();

});

[
    "#taskStatusFilter",

    "#taskPriorityFilter"

].forEach(selector => {

    $(selector).addEventListener(

        "change",

        renderSchedule

    );

});

// ============================================================
// 35. TẠO / SỬA LỊCH BẢO TRÌ
// ============================================================

function openTaskForm(id = "") {

    const task = db.tasks.find(
        t => t.id === id
    );

    const editing = !!task;

    openModal(

        editing
            ? "Sửa lịch bảo trì"
            : "Tạo lịch bảo trì",

        `

            <form id="taskForm" class="modal-form">

                <input
                    type="hidden"
                    name="taskId"
                    value="${textSafe(task?.id || "")}">

                <label>

                    ID máy

                    <select
                        name="machineId"
                        required
                        ${editing ? "disabled" : ""}>

                        ${
                            db.devices.map(d => `

                                <option
                                    value="${textSafe(d.id)}"
                                    ${task?.machineId === d.id
                                        ? "selected"
                                        : ""}>

                                    ${textSafe(d.id)}

                                </option>

                            `).join("")
                        }

                    </select>

                </label>

                <label>

                    Ngày bảo trì

                    <input
                        name="date"
                        type="date"
                        value="${
                            textSafe(
                                task?.date ||
                                chosenDay ||
                                today(1)
                            )
                        }"
                        required>

                </label>

                <label class="full-col">

                    Nội dung công việc

                    <input
                        name="title"
                        value="${textSafe(task?.title || "")}"
                        placeholder="Kiểm tra dụng cụ cắt..."
                        required>

                </label>

                <label>

                    Người phụ trách

                    <input
                        name="assignee"
                        value="${textSafe(task?.assignee || "")}"
                        required>

                </label>

                <label>

                    Ưu tiên

                    <select name="priority">

                        ${
                            Object.entries(PRIORITY_TEXT)
                                .map(([k, v]) => `

                                    <option
                                        value="${k}"
                                        ${task?.priority === k
                                            ? "selected"
                                            : ""}>

                                        ${v}

                                    </option>

                                `).join("")
                        }

                    </select>

                </label>

                <label>

                    Trạng thái

                    <select
                        name="status"
                        ${editing ? "" : "disabled"}>

                        ${
                            Object.entries(TASK_TEXT)
                                .map(([k, v]) => `

                                    <option
                                        value="${k}"
                                        ${task?.status === k
                                            ? "selected"
                                            : ""}>

                                        ${v}

                                    </option>

                                `).join("")
                        }

                    </select>

                </label>

                <div class="full-col">

                    <button
                        type="submit"
                        class="btn primary">

                        Lưu lịch bảo trì

                    </button>

                </div>

            </form>

        `
    );
}

$("#addTask").addEventListener("click", () => {

    openTaskForm();

});

// ============================================================
// 36. TAB BÁO CÁO - LỌC DỮ LIỆU
// ============================================================

// ============================================================
// TAB BÁO CÁO - LỌC DỮ LIỆU
// ============================================================

function filteredReports() {

    // Lấy thời gian được chọn

    const period = $("#reportPeriod").value;


    // Lấy thiết bị được chọn

    const machine = $("#reportDevice").value;


    // Lấy mức rủi ro được chọn

    const risk = $("#reportRiskFilter").value;


    // Xác định khoảng thời gian lọc

    const cutoff = period === "all"

        ? null

        : new Date(
            Date.now() - Number(period) * 86400000
        );


    // Lọc danh sách kết quả kiểm tra

    return [...db.inspections]

        .filter(r => {

            // Điều kiện 1: Thiết bị

            const matchesMachine =

                machine === "all" ||

                r.machineId === machine;


            // Điều kiện 2: Thời gian

            const matchesPeriod =

                !cutoff ||

                new Date(r.createdAt) >= cutoff;


            // Điều kiện 3: Mức rủi ro

            const matchesRisk =

                risk === "all" ||

                riskOf(r) === risk;


            // Phải thỏa mãn cả 3 điều kiện

            return (

                matchesMachine &&

                matchesPeriod &&

                matchesRisk

            );

        })


        // Sắp xếp kết quả mới nhất lên đầu

        .sort(

            (a, b) =>
                b.createdAt.localeCompare(a.createdAt)

        );

}

// ============================================================
// 37. TAB BÁO CÁO - HIỂN THỊ
// ============================================================

function renderReports() {

    const sel = $("#reportDevice");

    const old = sel.value;

    sel.innerHTML = `

        <option value="all">

            Tất cả thiết bị

        </option>

    ` + db.devices.map(d => `

        <option value="${textSafe(d.id)}">

            ${textSafe(d.id)}

        </option>

    `).join("");

    if (
        [...sel.options].some(
            x => x.value === old
        )
    ) {

        sel.value = old;

    }

    const data = filteredReports();

    const normal = data.filter(
        r => riskOf(r) === "Normal"
    ).length;

    const warning = data.filter(
        r => riskOf(r) === "Warning"
    ).length;

    const danger = data.filter(
        r => riskOf(r) === "Danger"
    ).length;

    renderKpis("#reportKpis", [

        {
            label: "Số lượt kiểm tra",
            value: number(data.length),
            icon: "☷"
        },

        {
            label: "Lượt cảnh báo",
            value: number(warning),
            color: "amber",
            icon: "⚠"
        },

        {
            label: "Lượt nguy cơ cao",
            value: number(danger),
            color: "red",
            icon: "♧"
        },

        {
            label: "Tỷ lệ bình thường",

            value: data.length

                ? (
                    normal / data.length * 100
                ).toFixed(1) + "%"

                : "0%",

            color: "green",

            icon: "✓"
        }

    ]);

    renderTrend(

        "#reportTrend",

        data

    );

    renderDonut("#reportDonut", [

        {
            label: "Bình thường",
            n: normal,
            color: "#1ba65b"
        },

        {
            label: "Cảnh báo",
            n: warning,
            color: "#ffb72c"
        },

        {
            label: "Nguy cơ cao",
            n: danger,
            color: "#ee4b56"
        }

    ], "lượt kiểm tra");

    $("#reportRows").innerHTML = data.map(r => `

        <tr>

            <td>

                ${timeView(r.createdAt)}

            </td>

            <td>

                <b>
                    ${textSafe(r.machineId)}
                </b>

            </td>

            <td>

                ${pct(scoreOf(r))}

            </td>

            <td>

                ${badge(riskOf(r))}

            </td>

            <td>

                ${
                    failureOf(r)
                        ? "Có nguy cơ"
                        : "Chưa có nguy cơ"
                }

            </td>

            <td>

                ${checkSource(r)}

            </td>

            <td>

                <button
                    class="icon-btn"
                    data-open-inspection="${textSafe(r.id)}">

                    Chi tiết

                </button>

            </td>

        </tr>

    `).join("") || `

        <tr>

            <td colspan="7" class="empty-cell">

                Không có kết quả kiểm tra phù hợp.

            </td>

        </tr>

    `;
}

// ============================================================
// CẬP NHẬT BÁO CÁO KHI THAY ĐỔI BỘ LỌC
// ============================================================

[
    "#reportPeriod",

    "#reportDevice",

    "#reportRiskFilter"

].forEach(selector => {

    $(selector).addEventListener(

        "change",

        renderReports

    );

});

// ============================================================
// LẤY KHUYẾN NGHỊ KIỂM TRA TỪ BACKEND
// ============================================================

async function getReportRecommendation(record) {

    const risk = riskOf(record);

    // ========================================================
    // TRƯỜNG HỢP 1: MÁY HOẠT ĐỘNG BÌNH THƯỜNG
    // ========================================================

    if (risk === "Normal") {

        return "Không có khuyến nghị riêng";

    }

    // ========================================================
    // TRƯỜNG HỢP 2: MÁY CẢNH BÁO HOẶC NGUY CƠ CAO
    // ========================================================

    // Lấy kết quả kiểm tra chi tiết từ SQLite

    const detail = await api(

        `/inspections/${encodeURIComponent(record.id)}`

    );

    // Lấy thông tin khuyến nghị của lượt kiểm tra

    const recommendation = detail.inspection_recommendation;

    if (!recommendation) {

        return "Không có dữ liệu khuyến nghị";

    }

    // Danh sách chứa các khuyến nghị

    const messages = [];

    // ========================================================
    // KHUYẾN NGHỊ CHUNG
    // ========================================================

    const generalAction = String(

        recommendation.general_action || ""

    ).trim();

    if (generalAction) {

        messages.push(generalAction);

    }

    // ========================================================
    // KHUYẾN NGHỊ RIÊNG THEO TỪNG THÔNG SỐ
    // ========================================================

    const recommendations = Array.isArray(

        recommendation.recommendations

    )

        ? recommendation.recommendations

        : [];

    recommendations.forEach(item => {

        const advice = String(

            item["Khuyến nghị kiểm tra"] || ""

        ).trim();

        if (!advice) {

            return;

        }

        // Lấy tên thông số

        const feature = item["Thông số"];

        // Chuyển tên thông số sang tiếng Việt

        const featureName =

            LABELS[feature] ||

            feature ||

            "";

        // Ghép tên thông số với nội dung khuyến nghị

        const message = featureName

            ? `${featureName}: ${advice}`

            : advice;

        messages.push(message);

    });

    // ========================================================
    // LOẠI BỎ KHUYẾN NGHỊ TRÙNG LẶP
    // ========================================================

    const uniqueMessages = [

        ...new Set(messages)

    ];

    // Không tìm thấy nội dung khuyến nghị

    if (!uniqueMessages.length) {

        return "Không có dữ liệu khuyến nghị";

    }

    // Ghép tất cả khuyến nghị vào một ô Excel

    return uniqueMessages.join(" | ");

}


// ============================================================
// XUẤT BÁO CÁO EXCEL / CSV KÈM KHUYẾN NGHỊ KIỂM TRA
// ============================================================

$("#reportExport").addEventListener("click", async () => {

    const button = $("#reportExport");

    // Tránh nhấn xuất file nhiều lần

    if (button.disabled) {

        return;

    }

    // Lấy dữ liệu theo bộ lọc báo cáo hiện tại

    const records = filteredReports();

    // Kiểm tra dữ liệu

    if (!records.length) {

        showToast(
            "Chưa có dữ liệu để xuất."
        );

        return;

    }

    // Lưu lại nội dung ban đầu của nút

    const originalHTML = button.innerHTML;

    // Vô hiệu hóa nút trong quá trình xuất

    button.disabled = true;

    try {

        const exportRecords = [];

        // Lấy khuyến nghị của từng lượt kiểm tra

        for (let i = 0; i < records.length; i++) {

            const record = records[i];

            button.textContent =

                `Đang chuẩn bị ${i + 1}/${records.length}...`;

            // Lấy khuyến nghị từ Backend

            const recommendation =

                await getReportRecommendation(record);

            // Thêm khuyến nghị vào dữ liệu xuất

            exportRecords.push({

                ...record,

                reportRecommendation: recommendation

            });

        }

        // Xuất file kèm cột khuyến nghị

        exportData(

            exportRecords,

            "MachineCare_bao_cao",

            true

        );

    } catch (error) {

        showToast(

            "Lỗi khi xuất báo cáo: " + error.message

        );

        console.error(

            "Lỗi xuất báo cáo:",

            error

        );

    } finally {

        // Khôi phục lại nút xuất báo cáo

        button.disabled = false;

        button.innerHTML = originalHTML;

    }

});

// ============================================================
// 38. POPUP / MODAL DÙNG CHUNG
// ============================================================

function openModal(title, content) {

    $("#modalTitle").textContent = title;

    $("#modalBody").innerHTML = content;

    $("#modalBackdrop").hidden = false;

}

function closeModal() {

    $("#modalBackdrop").hidden = true;

    $("#modalBody").innerHTML = "";

}

$("#closeModal").addEventListener("click", () => {

    closeModal();

});

$("#modalBackdrop").addEventListener("click", e => {

    if (e.target.id === "modalBackdrop") {

        closeModal();

    }

});

document.addEventListener("keydown", e => {

    if (e.key === "Escape") {

        closeModal();

    }

});

// ============================================================
// 39. XỬ LÝ CÁC NÚT XEM / SỬA / XÓA
// ============================================================

document.addEventListener("click", async event => {

    const action = event.target.closest(

        "[data-open-inspection]," +

        "[data-select-device]," +

        "[data-check-device]," +

        "[data-edit-device]," +

        "[data-delete-device]," +

        "[data-edit-task]," +

        "[data-delete-task]," +

        "[data-calendar-day]"

    );

    if (!action) {
        return;
    }

    try {

        const d = action.dataset;

        // ----------------------------------------------------
        // XEM CHI TIẾT KẾT QUẢ KIỂM TRA
        // ----------------------------------------------------

        if (d.openInspection) {

            const item = mapInspection(

                await api(

                    `/inspections/${encodeURIComponent(d.openInspection)}`

                )

            );

            openModal(

                `Kết quả: ${item.machineId} — ${timeView(item.createdAt)}`,

                resultHTML(item)

            );

        }

        // ----------------------------------------------------
        // KIỂM TRA THIẾT BỊ
        // ----------------------------------------------------

        else if (d.checkDevice) {

            checkDevice(d.checkDevice);

        }

        // ----------------------------------------------------
        // SỬA THIẾT BỊ
        // ----------------------------------------------------

        else if (d.editDevice) {

            openDeviceForm(d.editDevice);

        }

        // ----------------------------------------------------
        // CHỌN HÀNG THIẾT BỊ
        // ----------------------------------------------------

        else if (d.selectDevice) {

            selectedDeviceId = d.selectDevice;

            renderDevices();

        }

        // ----------------------------------------------------
        // SỬA CÔNG VIỆC BẢO TRÌ
        // ----------------------------------------------------

        else if (d.editTask) {

            openTaskForm(d.editTask);

        }

        // ----------------------------------------------------
        // CHỌN NGÀY TRÊN LỊCH
        // ----------------------------------------------------

        else if (d.calendarDay) {

            chosenDay = chosenDay === d.calendarDay
                ? ""
                : d.calendarDay;

            renderSchedule();

        }

        // ----------------------------------------------------
        // XÓA THIẾT BỊ QUA API
        // ----------------------------------------------------

        else if (

            d.deleteDevice &&

            confirm(
                `Xóa hồ sơ ${d.deleteDevice}? Máy có lịch sử sẽ không được xóa.`
            )

        ) {

            await api(

                `/machines/${deviceByCode(d.deleteDevice).backendId}`,

                "DELETE"

            );

            closeModal();

            await refreshData();

            renderCurrent();

        }

        // ----------------------------------------------------
        // XÓA CÔNG VIỆC BẢO TRÌ QUA API
        // ----------------------------------------------------

        else if (

            d.deleteTask &&

            confirm(
                "Xóa công việc bảo trì này?"
            )

        ) {

            await api(

                `/maintenance/${encodeURIComponent(d.deleteTask)}`,

                "DELETE"

            );

            await refreshData();

            renderCurrent();

        }

    } catch (e) {

        showToast(e.message);

    }

});

// ============================================================
// 40. CẬP NHẬT TRẠNG THÁI BẢO TRÌ
// ============================================================

document.addEventListener("change", async event => {

    const select = event.target.closest(
        "[data-task-status]"
    );

    if (!select) {
        return;
    }

    select.disabled = true;

    try {

        await api(

            `/maintenance/${encodeURIComponent(select.dataset.taskStatus)}`,

            "PATCH",

            {
                status: statusToAPI[select.value]
            }

        );

        await refreshData();

    } catch (e) {

        showToast(e.message);

    } finally {

        renderSchedule();

    }

});

// ============================================================
// 41. LƯU THIẾT BỊ VÀ LỊCH BẢO TRÌ VÀO SQLITE
// ============================================================

$("#modalBody").addEventListener("submit", async event => {

    const form = event.target;

    const id = form.getAttribute("id");

    if (
        !["deviceForm", "taskForm"].includes(id)
    ) {

        return;

    }

    event.preventDefault();

    const raw = Object.fromEntries(
        new FormData(form)
    );

    const submit = form.querySelector(
        '[type="submit"]'
    );

    submit.disabled = true;

    try {

        // ----------------------------------------------------
        // THÊM / SỬA THIẾT BỊ
        // ----------------------------------------------------

        if (id === "deviceForm") {

            const code = raw.id.trim();

            const name = raw.name.trim();

            if (!code || !name) {

                throw new Error(
                    "Mã và tên máy không được để trống."
                );

            }

            const editing = form.querySelector(
                '[name="id"]'
            ).readOnly;

            const body = {

                machine_name: name,

                is_active: raw.status === "active"

            };

            if (editing) {

                // Cập nhật thiết bị đã tồn tại.

                await api(

                    `/machines/${deviceByCode(code).backendId}`,

                    "PATCH",

                    body

                );

            } else {

                // Thêm thiết bị mới vào SQLite.

                await api(

                    "/machines",

                    "POST",

                    {
                        machine_code: code,

                        ...body
                    }

                );

            }

            selectedDeviceId = code;

        }

        // ----------------------------------------------------
        // THÊM / SỬA LỊCH BẢO TRÌ
        // ----------------------------------------------------

        else {

            const body = {

                maintenance_title:
                    raw.title.trim(),

                scheduled_date:
                    raw.date,

                assignee:
                    raw.assignee.trim(),

                priority:
                    raw.priority

            };

            if (raw.taskId) {

                // Cập nhật công việc bảo trì đã tồn tại.

                await api(

                    `/maintenance/${encodeURIComponent(raw.taskId)}`,

                    "PATCH",

                    {
                        ...body,

                        status: statusToAPI[raw.status]
                    }

                );

            } else {

                // Tạo công việc bảo trì mới.

                await api(

                    "/maintenance",

                    "POST",

                    {
                        ...body,

                        machine_id:
                            deviceByCode(
                                raw.machineId
                            ).backendId
                    }

                );

            }

        }

        closeModal();

        const synced = await refreshData();

        renderCurrent();

        showToast(

            synced
                ? "Đã lưu vào SQLite."
                : "Đã lưu, nhưng chưa tải lại được dữ liệu."

        );

    } catch (e) {

        showToast(e.message);

    } finally {

        submit.disabled = false;

    }

});

// ============================================================
// 42. KHỞI ĐỘNG ỨNG DỤNG
// ============================================================

// Chỉ lấy dữ liệu thật từ Backend.
// Không tạo dữ liệu demo.
// Không sử dụng LocalStorage.

switchMode("manual");

switchTab("check");

renderBatch();

// ============================================================
// END OF MAIN.JS
// ============================================================