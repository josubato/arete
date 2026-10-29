import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# dostawcy danych (services/ingest.PROVIDERS)
Provider = Literal["garmin", "apple"]


class ProfileIn(BaseModel):
    birth_date: date | None = None
    height_cm: int | None = None
    hr_max: int = 196
    hr_rest: int = 50
    goal_weight_kg: float | None = None
    weekly_loss_target_kg: float = 0.6
    target_protein_g_per_kg: float = 2.1
    race_date: date | None = None
    race_distance_km: float = 21.1


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True)


class MetricsIn(BaseModel):
    date: date
    weight_kg: float | None = None
    sleep_score: int | None = None
    sleep_hours: float | None = None
    hrv_overnight_ms: float | None = None
    body_battery_morning: int | None = None
    rhr: int | None = None
    calories_burned_total: int | None = None
    calories_burned_active: int | None = None
    steps: int | None = None
    sleep_deep_min: int | None = None
    body_battery_evening: int | None = None
    stress_avg: int | None = None
    training_status: str | None = None
    vo2max_running: float | None = None
    notes: str | None = None
    race_pred_5k_s: int | None = None
    race_pred_10k_s: int | None = None
    race_pred_half_s: int | None = None
    race_pred_marathon_s: int | None = None


class MetricsIngest(MetricsIn):
    """Dzien od dostawcy (worker, aplikacja iOS). Stare workery nie podaja zrodla - to Garmin."""
    source: Provider = "garmin"
    raw: dict | None = None


class MetricsOut(MetricsIn):
    model_config = ConfigDict(from_attributes=True)
    source: str | None = None


class ShiftIn(BaseModel):
    date: date
    shift_type: str  # morning|afternoon|night|day_off|vacation
    custom_note: str | None = None


class RecommendationOut(BaseModel):
    date: date
    rest_day: bool
    workout_label: str
    red_flags: list[str]
    degraded_from: str | None
    targets: dict | None          # None: brak ankiety (waga, wzrost, wiek) - nie zgadujemy
    facts: dict
    needs_survey: bool = False


class WorkoutIn(BaseModel):
    date: date
    type: str  # run|strength|mobility|other
    source: str = "arete"
    external_id: str | None = Field(default=None, max_length=128)
    garmin_activity_id: str | None = None
    garmin_workout_id: str | None = None
    title: str | None = None
    duration_min: int | None = None
    distance_km: float | None = None
    avg_hr: int | None = None
    max_hr: int | None = None
    avg_pace_min_per_km: float | None = None
    calories: int | None = None
    zone_distribution: dict | None = None
    exercises: list | None = None
    rpe: int | None = None
    notes: str | None = None
    completed: bool = True
    cadence_spm: float | None = None
    ground_contact_ms: float | None = None
    vertical_oscillation_cm: float | None = None
    vertical_ratio_pct: float | None = None
    stride_length_m: float | None = None
    elevation_gain_m: int | None = None
    aerobic_te: float | None = None
    anaerobic_te: float | None = None
    # feed: dokladny start i sport wg Garmina (running, cycling, walking...)
    start_time: datetime | None = None
    activity_type: str | None = None


class WorkoutIngest(WorkoutIn):
    """Aktywnosc od dostawcy. Stare workery podaja tylko garmin_activity_id."""
    type: Literal["run", "strength", "mobility", "other"]
    source: Provider = "garmin"
    raw: dict | None = None

    @model_validator(mode="after")
    def _legacy_garmin_id(self):
        if self.external_id is None and self.source == "garmin":
            self.external_id = self.garmin_activity_id
        if not self.external_id:
            raise ValueError("external_id jest wymagane")
        return self


class WorkoutOut(WorkoutIn):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID | None = None
    visibility: str | None = None



class CustomExercise(BaseModel):
    name: str
    sets: int = 3
    reps: int = 10
    rest: int = 90
    weight_kg: float | None = None


class CustomWorkoutIn(BaseModel):
    name: str
    sex: str = "male"
    exercises: list[CustomExercise]
    notes: str | None = None
    scheduled_for: date | None = None


class CustomWorkoutOut(CustomWorkoutIn):
    model_config = ConfigDict(from_attributes=True)
    id: str | None = None
    pushed_at: str | None = None
    garmin_workout_id: str | None = None


class MeasurementIn(BaseModel):
    date: date
    weight_kg: float | None = None
    neck_cm: float | None = None
    chest_cm: float | None = None
    arm_cm: float | None = None
    waist_cm: float | None = None
    belly_cm: float | None = None
    hip_cm: float | None = None
    thigh_cm: float | None = None
    calf_cm: float | None = None
    body_fat_pct: float | None = None
    notes: str | None = None


class MeasurementOut(MeasurementIn):
    model_config = ConfigDict(from_attributes=True)
    # wyliczane z obwodow i wzrostu (services/measurements.py)
    est_body_fat_pct: float | None = None
    fat_mass_kg: float | None = None
    lean_mass_kg: float | None = None
    waist_to_height: float | None = None
