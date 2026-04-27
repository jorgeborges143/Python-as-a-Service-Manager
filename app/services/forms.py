"""WTForms for service management."""

import json
from wtforms import (
    Form,
    StringField,
    TextAreaField,
    BooleanField,
    SelectField,
    IntegerField,
    FieldList,
    FormField,
    HiddenField,
)
from wtforms.validators import DataRequired, Optional as OptionalValidator, NumberRange


class EnvVarForm(Form):
    """Sub-form for a single environment variable."""

    key = StringField("Key", validators=[OptionalValidator()])
    value = StringField("Value", validators=[OptionalValidator()])


class ServiceForm:
    """Service creation/editing form.

    Because this form has many fields, we build it as a standard WTForms Form
    and validate manually in the route to keep the template flexible.
    """

    # Basic
    name = StringField("Service name", validators=[DataRequired()])
    description = TextAreaField("Description", validators=[OptionalValidator()])
    run_user = StringField("Run as user", validators=[DataRequired()], default="root")
    run_group = StringField("Run as group", validators=[OptionalValidator()])
    working_directory = StringField("Working directory", validators=[DataRequired()])
    script_path = StringField("Python script path", validators=[DataRequired()])
    venv_path = StringField("Virtualenv path", validators=[OptionalValidator()])
    python_executable = StringField("Python executable", validators=[OptionalValidator()])
    arguments = TextAreaField(
        "Arguments (JSON list, e.g. [\"--port\", \"8080\"])",
        validators=[OptionalValidator()],
    )
    env_file_path = StringField(".env file path", validators=[OptionalValidator()])
    restart_policy = SelectField(
        "Restart policy",
        choices=[
            ("no", "no"),
            ("on-success", "on-success"),
            ("on-failure", "on-failure"),
            ("on-abnormal", "on-abnormal"),
            ("on-watchdog", "on-watchdog"),
            ("on-abort", "on-abort"),
            ("always", "always"),
        ],
        default="on-failure",
    )
    restart_sec = IntegerField("Restart delay (seconds)", default=5, validators=[NumberRange(min=0)])
    start_on_boot = BooleanField("Start on boot", default=True)

    # Systemd
    after_targets = StringField("After targets", default="network.target")
    wants_targets = StringField("Wants targets")
    service_type = SelectField(
        "Type",
        choices=[
            ("simple", "simple"),
            ("forking", "forking"),
            ("oneshot", "oneshot"),
            ("dbus", "dbus"),
            ("notify", "notify"),
            ("idle", "idle"),
        ],
        default="simple",
    )
    timeout_start_sec = IntegerField("TimeoutStartSec", validators=[OptionalValidator(), NumberRange(min=0)])
    timeout_stop_sec = IntegerField("TimeoutStopSec", validators=[OptionalValidator(), NumberRange(min=0)])
    kill_signal = SelectField(
        "KillSignal",
        choices=[("", "(default)"), ("SIGTERM", "SIGTERM"), ("SIGKILL", "SIGKILL"), ("SIGHUP", "SIGHUP"), ("SIGINT", "SIGINT")],
        default="",
    )
    kill_mode = SelectField(
        "KillMode",
        choices=[("", "(default)"), ("control-group", "control-group"), ("process", "process"), ("mixed", "mixed"), ("none", "none")],
        default="",
    )
    standard_output = SelectField(
        "StandardOutput",
        choices=[("journal", "journal"), ("inherit", "inherit"), ("null", "null"), ("tty", "tty")],
        default="journal",
    )
    standard_error = SelectField(
        "StandardError",
        choices=[("journal", "journal"), ("inherit", "inherit"), ("null", "null"), ("tty", "tty")],
        default="journal",
    )
    wanted_by = StringField("WantedBy", default="multi-user.target")

    # Security
    no_new_privileges = BooleanField("NoNewPrivileges")
    private_tmp = BooleanField("PrivateTmp")
    protect_system = SelectField(
        "ProtectSystem",
        choices=[("", "(default)"), ("yes", "yes"), ("no", "no"), ("read-only", "read-only"), ("strict", "strict")],
        default="",
    )
    protect_home = SelectField(
        "ProtectHome",
        choices=[("", "(default)"), ("yes", "yes"), ("no", "no"), ("read-only", "read-only")],
        default="",
    )
    read_write_paths = TextAreaField("ReadWritePaths (one per line)")
    capability_bounding_set = StringField("CapabilityBoundingSet")
    restrict_address_families = StringField("RestrictAddressFamilies")

    # Repeatable env vars (managed via JSON hidden field in UI)
    environment_variables_json = HiddenField("Environment variables JSON")

