import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .grades import GRADES, RANGES, cumulative

# 80% 双侧置信带（约 ±1.282 个训练加权残差标准差）
BAND_Z = 1.282


class PressureModel:
    def __init__(self, evidence):
        """evidence 为 merge_coupon_evidence 的无矛盾结果，每试片仅一条。"""
        entries = list(evidence.values())
        rows = [entry["row"] for entry in entries]
        weights = np.array([entry["weight"] for entry in entries], dtype=float)
        self.bounds = {
            field: (min(row[field] for row in rows), max(row[field] for row in rows))
            for field in RANGES
        }
        self.model = fit(rows, weights, ordinal=False)
        self.baseline = fit(rows, weights, ordinal=True)
        self.training_coupons = len(rows)
        self.training_weight = float(weights.sum())
        residuals = np.array(
            [entry["target_kpa"] - self.predict(entry["row"]) for entry in entries]
        )
        self.residual_std = float(np.sqrt(np.sum(weights * residuals**2) / weights.sum()))
        self.floor_coupons = sum(1 for entry in entries if entry["status"] == "floor")

    def outside(self, row):
        return "、".join(
            label for field, label in RANGES.items()
            if not self.bounds[field][0] <= row[field] <= self.bounds[field][1]
        )

    def predict(self, row):
        return max(0.0, float(self.model.predict([features(row)])[0]))

    def band(self, row):
        point = self.predict(row)
        return (
            round(max(0.0, point - BAND_Z * self.residual_std), 3),
            round(point + BAND_Z * self.residual_std, 3),
        )

    def evaluate(self, holdout_entries):
        # 严格下限试片没有确定的停滑真值，不参与 MAE；超历史范围者同样剔除。
        measured = [
            entry for entry in holdout_entries
            if entry["status"] == "observed" and not self.outside(entry["row"])
        ]
        if len(measured) < 8:
            raise ValueError("至少需要 8 条载荷和厚度均落在训练范围内的留出实测试片。")
        truth = [entry["target_kpa"] for entry in measured]
        ordinary = self.baseline.predict([features(entry["row"], ordinal=True) for entry in measured])
        cumulative_predictions = [self.predict(entry["row"]) for entry in measured]
        weighted_rmse = float(np.sqrt(sum(
            entry["weight"] * (entry["target_kpa"] - self.predict(entry["row"])) ** 2
            for entry in measured
        ) / sum(entry["weight"] for entry in measured)))
        floor_holdout = sum(1 for entry in holdout_entries if entry["status"] == "floor")
        return [
            {"label": "等间距整数基线留出 MAE（kPa）", "value": float(round(mean_absolute_error(truth, ordinary), 3))},
            {"label": "累计对比留出 MAE（kPa）", "value": float(round(mean_absolute_error(truth, cumulative_predictions), 3))},
            {"label": "纳入留出的实测试片", "value": len(measured)},
            {"label": "留出中仅给严格下限的试片（不参与 MAE）", "value": floor_holdout},
            {"label": "去重后训练试片数", "value": self.training_coupons},
            {"label": "训练证据批次权重合计", "value": self.training_weight},
            {"label": "训练加权残差 RMSE（kPa）", "value": round(weighted_rmse, 3)},
        ]


def features(row, ordinal=False):
    grade = row["backing_grade"]
    encoded = [GRADES.index(grade)] if ordinal else cumulative(grade)
    return [row[field] for field in RANGES] + encoded


def fit(rows, weights, ordinal):
    model = make_pipeline(StandardScaler(), Ridge(alpha=0.25))
    return model.fit(
        [features(row, ordinal=ordinal) for row in rows],
        [row["slip_stop_kpa"] for row in rows],
        ridge__sample_weight=weights,
    )
