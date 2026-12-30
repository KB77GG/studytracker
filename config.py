import os

# 获取当前文件所在的文件夹路径
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

def _load_env_file(path: str) -> None:
    """Load environment variables from a .env file if present."""
    if not os.path.exists(path):
        return
    try:
        with open(path, encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip("'").strip('"')
                if key and key not in os.environ:
                    os.environ[key] = value
    except Exception:
        # Fail silently to avoid blocking app startup
        pass

_load_env_file(os.path.join(BASE_DIR, ".env"))


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    # UI rollout only. Existing accounts, materials and records keep their own guards.
    PRACTICE_DESK_ENABLED = os.environ.get("PRACTICE_DESK_ENABLED") == "1"
    PRACTICE_DESK_USER_IDS = os.environ.get("PRACTICE_DESK_USER_IDS", "")
    # The desktop app has its own HTTPS origin, switch and pilot account.
    PRACTICE_DESKTOP_ENABLED = os.environ.get("PRACTICE_DESKTOP_ENABLED") == "1"
    PRACTICE_DESKTOP_HOSTS = os.environ.get("PRACTICE_DESKTOP_HOSTS", "")
    PRACTICE_DESKTOP_USER_IDS = os.environ.get("PRACTICE_DESKTOP_USER_IDS", "")
    # Additional app-only students. Never enroll these users in web or mini-program QR.
    PRACTICE_PWA_USER_IDS = os.environ.get("PRACTICE_PWA_USER_IDS", "")
    # Both lists require the desk and install switches for the standalone address.
    PRACTICE_INSTALL_ENABLED = os.environ.get("PRACTICE_INSTALL_ENABLED") == "1"
    PRACTICE_APP_UI_V2_ENABLED = os.environ.get("PRACTICE_APP_UI_V2_ENABLED") == "1"
    PRACTICE_APP_LIBRARY_V2_ENABLED = os.environ.get("PRACTICE_APP_LIBRARY_V2_ENABLED") == "1"
    PRACTICE_APP_READING_V2_ENABLED = os.environ.get("PRACTICE_APP_READING_V2_ENABLED") == "1"
    PRACTICE_APP_LISTENING_V2_ENABLED = os.environ.get("PRACTICE_APP_LISTENING_V2_ENABLED") == "1"
    PRACTICE_APP_REVIEW_V2_ENABLED = os.environ.get("PRACTICE_APP_REVIEW_V2_ENABLED") == "1"
    PRACTICE_APP_WORDS_V2_ENABLED = os.environ.get("PRACTICE_APP_WORDS_V2_ENABLED") == "1"
    PRACTICE_APP_WORD_STUDY_V2_ENABLED = os.environ.get("PRACTICE_APP_WORD_STUDY_V2_ENABLED") == "1"
    PRACTICE_APP_WORD_HISTORY_V2_ENABLED = os.environ.get("PRACTICE_APP_WORD_HISTORY_V2_ENABLED") == "1"
    # Teachers may replace the mock paper of one student. Needs the table from
    # scripts/create_mock_exam_replacement_table.py. Off stops new replacements only:
    # sittings which were replaced stay void.
    MOCK_EXAM_REPLACEMENT_ENABLED = _env_bool("MOCK_EXAM_REPLACEMENT_ENABLED")
    # Mini-program QR login for the practice website. Off unless set to "1"; it also needs
    # the study desk on and the account listed in PRACTICE_DESK_USER_IDS.
    PRACTICE_QR_LOGIN_ENABLED = os.environ.get("PRACTICE_QR_LOGIN_ENABLED") == "1"
    # Production must provide a random value in .env/environment; keep the
    # development fallback so local tests and a fresh checkout still boot.
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-key-change-later")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE")

    # Reuse assigned practice tasks; enable only after web acceptance.
    PRACTICE_VOCABULARY_WEB_ENABLED = _env_bool("PRACTICE_VOCABULARY_WEB_ENABLED")

    # Pilot policy also requires an explicitly enabled per-student enrollment.
    # Default-off deployment creates no queue records or changed student flow.
    VOCABULARY_ERROR_REVIEW_ENABLED = _env_bool("VOCABULARY_ERROR_REVIEW_ENABLED")
    # Parsed and validated by the opt-in service; OFF remains independent of
    # policy parameters and new tables. Defaults reflect the approved pilot.
    VOCABULARY_ERROR_REVIEW_DAILY_LIMIT = os.environ.get("VOCABULARY_ERROR_REVIEW_DAILY_LIMIT", 20)
    VOCABULARY_ERROR_REVIEW_SAMPLE_LIMIT = os.environ.get("VOCABULARY_ERROR_REVIEW_SAMPLE_LIMIT", 4)
    VOCABULARY_ERROR_REVIEW_MAINTENANCE_LIMIT = os.environ.get("VOCABULARY_ERROR_REVIEW_MAINTENANCE_LIMIT", 10)
    VOCABULARY_ERROR_REVIEW_SUCCESS_INTERVAL_DAYS = os.environ.get("VOCABULARY_ERROR_REVIEW_SUCCESS_INTERVAL_DAYS", 2)
    VOCABULARY_ERROR_REVIEW_FAILURE_LIMIT = os.environ.get("VOCABULARY_ERROR_REVIEW_FAILURE_LIMIT", 3)
    VOCABULARY_ERROR_REVIEW_PAUSE_DAYS = os.environ.get("VOCABULARY_ERROR_REVIEW_PAUSE_DAYS", 7)
    VOCABULARY_ERROR_REVIEW_OVERDUE_DAYS = os.environ.get("VOCABULARY_ERROR_REVIEW_OVERDUE_DAYS", 7)

    # Capability links may be generated behind a TLS-terminating proxy. Set
    # this to ``https`` in production; the review helper also accepts a
    # validated X-Forwarded-Proto value when this is unset.
    MOCK_REVIEW_PUBLIC_SCHEME = os.environ.get("MOCK_REVIEW_PUBLIC_SCHEME", "")

    # Always reload templates when source changes (prevents stale cache)
    TEMPLATES_AUTO_RELOAD = True

    # 数据库路径：在当前项目文件夹下自动生成 app.db
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(BASE_DIR, "app.db")

    # 关闭不必要的警告
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # 证据文件保存目录
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")

    # TOEFL v2 学生录音必须位于公共 /uploads 树之外，只能经鉴权接口播放。
    TOEFL_MOCK_RECORDING_FOLDER = os.environ.get(
        "TOEFL_MOCK_RECORDING_FOLDER",
        os.path.join(BASE_DIR, "private_uploads", "toefl_mock"),
    )

    # 上传文件大小限制（100MB，精听音频可能较大）
    MAX_CONTENT_LENGTH = 100 * 1024 * 1024

    # 课堂模式口令：老师上课进入刷题库的轻量门禁，验证通过后写长效 cookie
    # No built-in code: this repository is public, and an open classroom room shows every
    # paper's answers. Until the server environment sets one, classroom mode stays closed.
    CLASSROOM_PASSCODE = os.environ.get("CLASSROOM_PASSCODE", "")

    # WeChat credentials (from environment)
    WECHAT_APPID = os.environ.get("WECHAT_APPID") or os.environ.get("WECHAT_APP_ID") or "wx75cdd8fc1ca68c69"
    WECHAT_SECRET = os.environ.get("WECHAT_SECRET") or os.environ.get("WECHAT_APP_SECRET") or "d50cb0a992515238c9807950fed29bf1"
    WECHAT_TASK_TEMPLATE_ID = os.environ.get(
        "WECHAT_TASK_TEMPLATE_ID",
        "AehPa5pMUTnQqXgq-q-wxe89cbwviDdZzJCrBNkhuOA",
    )
    WECHAT_COURSE_TEMPLATE_ID = os.environ.get(
        "WECHAT_COURSE_TEMPLATE_ID",
        "AehPa5pMUTnQqXgq-q-wxTAMZyVU-qdkxaO9rbpo-QI",
    )
    WECHAT_FEEDBACK_TEMPLATE_ID = os.environ.get(
        "WECHAT_FEEDBACK_TEMPLATE_ID",
        "jh8kXPp8x2qnzE3g894HlDzdJ5j7ItGHVG0Qx6oD7PA",
    )

    # Scheduler system integration
    SCHEDULER_BASE_URL = os.environ.get("SCHEDULER_BASE_URL", "http://aliyun-server:5000")
    SCHEDULER_PUSH_TOKEN = os.environ.get("SCHEDULER_PUSH_TOKEN")

    # 允许查看“全部老师课表”的老师账号白名单（username 或 wechat_openid，逗号分隔）。
    # 默认包含管理员周鑫的账号；admin 角色无需在此列表也始终放行。
    ALL_SCHEDULE_TEACHER_ACCOUNTS = os.environ.get(
        "ALL_SCHEDULE_TEACHER_ACCOUNTS",
        "wx_oA29_7Tb_1769054609_638",
    )

    # DeepSeek API (IELTS speaking evaluation)
    DEEPSEEK_API_BASE = os.environ.get("DEEPSEEK_API_BASE", "https://api.deepseek.com")
    DEEPSEEK_CHAT_URL = os.environ.get("DEEPSEEK_CHAT_URL")
    DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY")
    DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
    DEEPSEEK_TIMEOUT = os.environ.get("DEEPSEEK_TIMEOUT", "90")
    DEEPSEEK_RETRIES = os.environ.get("DEEPSEEK_RETRIES", "1")

    # Aliyun ASR (DashScope Model Studio)
    ALIYUN_API_KEY = os.environ.get("ALIYUN_API_KEY")
    ALIYUN_ASR_MODEL = os.environ.get("ALIYUN_ASR_MODEL", "paraformer-v2")
    ALIYUN_ASR_REGION = os.environ.get("ALIYUN_ASR_REGION", "cn-beijing")
    ALIYUN_ASR_HOST = os.environ.get("ALIYUN_ASR_HOST", "")
    ALIYUN_ASR_POLL_INTERVAL = os.environ.get("ALIYUN_ASR_POLL_INTERVAL", "1.0")
    ALIYUN_ASR_MAX_WAIT = os.environ.get("ALIYUN_ASR_MAX_WAIT", "45")
    ALIYUN_QWEN_MODEL = os.environ.get("ALIYUN_QWEN_MODEL", "qwen3.6-plus")
    ALIYUN_QWEN_CHAT_URL = os.environ.get(
        "ALIYUN_QWEN_CHAT_URL",
        "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
    )
    ALIYUN_TTS_MODEL = os.environ.get("ALIYUN_TTS_MODEL", "qwen3-tts-flash")
    ALIYUN_TTS_VOICE = os.environ.get("ALIYUN_TTS_VOICE", "Cherry")
    ALIYUN_TTS_LANGUAGE = os.environ.get("ALIYUN_TTS_LANGUAGE", "English")

    # Dictation TTS provider preference (prewarm / helpers). proxy_tts itself
    # runs a quality-gated hybrid: Youdao v1 human recording for base words,
    # pre-baked Kokoro cache when Youdao would only give a v2 synth voice, and
    # the licensed DashScope voice when the dictionary source has no recording.
    DICTATION_TTS_PROVIDER_ORDER = os.environ.get(
        "DICTATION_TTS_PROVIDER_ORDER",
        "youdao,kokoro,dashscope",
    )
    DICTATION_TTS_GENERATION_PROVIDER_ORDER = os.environ.get(
        "DICTATION_TTS_GENERATION_PROVIDER_ORDER",
        "youdao,dashscope",
    )

    # Local Piper TTS for dictation word playback
    PIPER_TTS_ENABLED = os.environ.get("PIPER_TTS_ENABLED", "0")
    PIPER_TTS_DIR = os.environ.get("PIPER_TTS_DIR", os.path.join(BASE_DIR, "data", "piper"))
    PIPER_TTS_VOICE = os.environ.get("PIPER_TTS_VOICE", "en_US-lessac-high")
    PIPER_TTS_LENGTH_SCALE = os.environ.get("PIPER_TTS_LENGTH_SCALE", "1.15")
    PIPER_TTS_NOISE_SCALE = os.environ.get("PIPER_TTS_NOISE_SCALE", "")
    PIPER_TTS_NOISE_W_SCALE = os.environ.get("PIPER_TTS_NOISE_W_SCALE", "")

    # Local Kokoro ONNX TTS for dictation word playback
    KOKORO_TTS_ENABLED = os.environ.get("KOKORO_TTS_ENABLED", "0")
    KOKORO_TTS_DIR = os.environ.get("KOKORO_TTS_DIR", os.path.join(BASE_DIR, "data", "kokoro"))
    KOKORO_TTS_MODEL_URL = os.environ.get(
        "KOKORO_TTS_MODEL_URL",
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx",
    )
    KOKORO_TTS_VOICES_URL = os.environ.get(
        "KOKORO_TTS_VOICES_URL",
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
    )
    KOKORO_TTS_VOICE = os.environ.get("KOKORO_TTS_VOICE", "af_heart")
    KOKORO_TTS_LANG = os.environ.get("KOKORO_TTS_LANG", "en-us")
    KOKORO_TTS_SPEED = os.environ.get("KOKORO_TTS_SPEED", "0.88")
    KOKORO_TTS_AUTO_DOWNLOAD = os.environ.get("KOKORO_TTS_AUTO_DOWNLOAD", "0")
    DICTATION_TTS_REPEAT_COUNT = os.environ.get("DICTATION_TTS_REPEAT_COUNT", "1")
    DICTATION_TTS_PROVIDER_TIMEOUT = os.environ.get("DICTATION_TTS_PROVIDER_TIMEOUT", "8")
    ALIYUN_AICONTENT_AK_ID = os.environ.get("ALIYUN_AICONTENT_AK_ID")
    ALIYUN_AICONTENT_AK_SECRET = os.environ.get("ALIYUN_AICONTENT_AK_SECRET")
    ALIYUN_ORAL_APP_KEY = os.environ.get("ALIYUN_ORAL_APP_KEY")
    ALIYUN_ORAL_APP_SECRET = os.environ.get("ALIYUN_ORAL_APP_SECRET")
    ALIYUN_ORAL_AUTH_ENDPOINTS = os.environ.get(
        "ALIYUN_ORAL_AUTH_ENDPOINTS",
        "https://api.cloud.ssapi.cn/auth/authorize,https://gate-01.api.cloud.ssapi.cn/auth/authorize,https://gate-02.api.cloud.ssapi.cn/auth/authorize,https://gate-03.api.cloud.ssapi.cn/auth/authorize",
    )
    ALIYUN_ORAL_AUTH_TIMEOUT = os.environ.get("ALIYUN_ORAL_AUTH_TIMEOUT", "10")
    ALIYUN_ORAL_WARRANT_AVAILABLE = os.environ.get("ALIYUN_ORAL_WARRANT_AVAILABLE", "7200")
    ALIYUN_ORAL_TASK_SUBMIT_URL = os.environ.get(
        "ALIYUN_ORAL_TASK_SUBMIT_URL",
        "https://aiservice.ssapi.cn/api/v1/oralEvaluation/classTaskSubmit",
    )
    ALIYUN_ORAL_TASK_QUERY_URL = os.environ.get(
        "ALIYUN_ORAL_TASK_QUERY_URL",
        "https://aiservice.ssapi.cn/api/v1/oralEvaluation/classTaskQuery",
    )
    ALIYUN_ORAL_TASK_TIMEOUT = os.environ.get("ALIYUN_ORAL_TASK_TIMEOUT", "12")
    ALIYUN_ORAL_TASK_MAX_WAIT = os.environ.get("ALIYUN_ORAL_TASK_MAX_WAIT", "20")
    ALIYUN_ORAL_TASK_POLL_INTERVAL = os.environ.get("ALIYUN_ORAL_TASK_POLL_INTERVAL", "1.0")

    # Tencent SOE (spoken pronunciation engine)
    TENCENT_SOE_ENABLED = os.environ.get("TENCENT_SOE_ENABLED", "0")
    TENCENT_SECRET_ID = os.environ.get("TENCENT_SECRET_ID")
    TENCENT_SECRET_KEY = os.environ.get("TENCENT_SECRET_KEY")
    TENCENT_SOE_ENDPOINT = os.environ.get("TENCENT_SOE_ENDPOINT", "soe.tencentcloudapi.com")
    TENCENT_SOE_VERSION = os.environ.get("TENCENT_SOE_VERSION", "2018-07-24")
    TENCENT_SOE_REGION = os.environ.get("TENCENT_SOE_REGION", "")
    TENCENT_SOE_APP_ID = os.environ.get("TENCENT_SOE_APP_ID", "")
    TENCENT_SOE_WS_HOST = os.environ.get("TENCENT_SOE_WS_HOST", "soe.cloud.tencent.com")
    TENCENT_SOE_ENGINE_MODEL_TYPE = os.environ.get("TENCENT_SOE_ENGINE_MODEL_TYPE", "16k_en")
    TENCENT_SOE_SSL_VERIFY = os.environ.get("TENCENT_SOE_SSL_VERIFY", "1")
    TENCENT_SOE_VOICE_ENCODE_TYPE = os.environ.get("TENCENT_SOE_VOICE_ENCODE_TYPE", "1")
    TENCENT_SOE_SCORE_COEFF = os.environ.get("TENCENT_SOE_SCORE_COEFF", "4.0")
    TENCENT_SOE_TIMEOUT = os.environ.get("TENCENT_SOE_TIMEOUT", "20")
    TENCENT_SOE_MAX_AUDIO_BYTES = os.environ.get("TENCENT_SOE_MAX_AUDIO_BYTES", "980000")
