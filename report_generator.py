import uuid
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from enum import Enum

from models import WeeklyReport, HealthInsight
from database import DatabaseManager
from analyzer import HealthAnalyzer


class ReportPriority(Enum):
    HIGH = "高优先级"
    MEDIUM = "中优先级"
    LOW = "低优先级"


class HealthRecommendations:
    SLEEP_GUIDELINES = {
        "optimal_hours": 7.0,
        "min_hours": 6.0,
        "max_hours": 9.0,
        "optimal_efficiency": 85.0,
        "deep_sleep_ratio_min": 0.15,
        "deep_sleep_ratio_max": 0.25
    }
    
    ACTIVITY_GUIDELINES = {
        "daily_steps_goal": 8000,
        "active_minutes_goal": 30,
        "weekly_activity_days": 5
    }
    
    HR_GUIDELINES = {
        "resting_hr_optimal_min": 50,
        "resting_hr_optimal_max": 70,
        "resting_hr_warning_high": 85,
        "hrv_optimal_min": 30
    }


class WeeklyReportGenerator:
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
        self.analyzer = HealthAnalyzer(db_manager)
    
    def get_week_dates(self, reference_date: Optional[date] = None) -> Tuple[date, date]:
        if reference_date is None:
            reference_date = date.today()
        
        end_date = reference_date
        days_since_monday = end_date.weekday()
        start_date = end_date - timedelta(days=days_since_monday + 6)
        
        return start_date, end_date
    
    def generate_report(self, start_date: Optional[date] = None,
                        end_date: Optional[date] = None) -> WeeklyReport:
        if start_date is None or end_date is None:
            start_date, end_date = self.get_week_dates()
        
        report_id = f"report_{start_date.strftime('%Y%m%d')}_{end_date.strftime('%Y%m%d')}"
        
        summary = self._generate_summary(start_date, end_date)
        trends = self._analyze_trends(start_date, end_date)
        correlations = self._analyze_correlations(start_date, end_date)
        recommendations = self._generate_recommendations(
            summary, trends, correlations, start_date, end_date
        )
        raw_data_summary = self._generate_raw_data_summary(start_date, end_date)
        
        report = WeeklyReport(
            report_id=report_id,
            start_date=start_date,
            end_date=end_date,
            generated_at=datetime.now(),
            summary=summary,
            trends=trends,
            correlations=correlations,
            recommendations=recommendations,
            raw_data_summary=raw_data_summary
        )
        
        self.db_manager.save_weekly_report(report)
        
        return report
    
    def _generate_summary(self, start_date: date, end_date: date) -> Dict[str, Any]:
        df = self.analyzer.get_combined_metrics(start_date, end_date)
        
        if df.empty:
            return {
                "error": "No data available for the period",
                "data_days": 0
            }
        
        data_days = len(df)
        
        summary = {
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "data_days": data_days
            },
            "sleep": self._summarize_sleep(df),
            "activity": self._summarize_activity(df),
            "heart_rate": self._summarize_heart_rate(df),
            "weight": self._summarize_weight(df)
        }
        
        return summary
    
    def _summarize_sleep(self, df) -> Dict[str, Any]:
        if "sleep_total_minutes" not in df.columns:
            return {}
        
        sleep_col = df["sleep_total_minutes"].dropna()
        efficiency_col = df["sleep_efficiency"].dropna()
        deep_col = df["sleep_deep_minutes"].dropna()
        
        summary = {
            "total_days": len(sleep_col),
            "avg_total_minutes": round(sleep_col.mean(), 1) if not sleep_col.empty else None,
            "avg_total_hours": round(sleep_col.mean() / 60, 1) if not sleep_col.empty else None,
            "avg_efficiency": round(efficiency_col.mean(), 1) if not efficiency_col.empty else None,
            "avg_deep_minutes": round(deep_col.mean(), 1) if not deep_col.empty else None,
            "good_sleep_days": 0,
            "poor_sleep_days": 0
        }
        
        if not sleep_col.empty:
            good_threshold = HealthRecommendations.SLEEP_GUIDELINES["min_hours"] * 60
            summary["good_sleep_days"] = int((sleep_col >= good_threshold).sum())
            summary["poor_sleep_days"] = int((sleep_col < good_threshold).sum())
        
        return summary
    
    def _summarize_activity(self, df) -> Dict[str, Any]:
        if "activity_steps" not in df.columns:
            return {}
        
        steps_col = df["activity_steps"].dropna()
        active_col = df["activity_active_minutes"].dropna()
        calories_col = df["activity_calories"].dropna()
        
        summary = {
            "total_days": len(steps_col),
            "avg_steps": round(steps_col.mean(), 0) if not steps_col.empty else None,
            "avg_active_minutes": round(active_col.mean(), 1) if not active_col.empty else None,
            "avg_calories": round(calories_col.mean(), 1) if not calories_col.empty else None,
            "steps_goal_met_days": 0,
            "active_goal_met_days": 0
        }
        
        if not steps_col.empty:
            steps_goal = HealthRecommendations.ACTIVITY_GUIDELINES["daily_steps_goal"]
            summary["steps_goal_met_days"] = int((steps_col >= steps_goal).sum())
        
        if not active_col.empty:
            active_goal = HealthRecommendations.ACTIVITY_GUIDELINES["active_minutes_goal"]
            summary["active_goal_met_days"] = int((active_col >= active_goal).sum())
        
        return summary
    
    def _summarize_heart_rate(self, df) -> Dict[str, Any]:
        if "hr_resting" not in df.columns:
            return {}
        
        resting_col = df["hr_resting"].dropna()
        hrv_col = df["hr_variability"].dropna()
        
        summary = {
            "total_days": len(resting_col),
            "avg_resting_hr": round(resting_col.mean(), 1) if not resting_col.empty else None,
            "avg_hrv": round(hrv_col.mean(), 1) if not hrv_col.empty else None,
            "optimal_resting_days": 0,
            "high_resting_days": 0
        }
        
        if not resting_col.empty:
            hr_min = HealthRecommendations.HR_GUIDELINES["resting_hr_optimal_min"]
            hr_max = HealthRecommendations.HR_GUIDELINES["resting_hr_optimal_max"]
            hr_warning = HealthRecommendations.HR_GUIDELINES["resting_hr_warning_high"]
            
            summary["optimal_resting_days"] = int(((resting_col >= hr_min) & (resting_col <= hr_max)).sum())
            summary["high_resting_days"] = int((resting_col > hr_warning).sum())
        
        return summary
    
    def _summarize_weight(self, df) -> Dict[str, Any]:
        if "weight_kg" not in df.columns:
            return {}
        
        weight_col = df["weight_kg"].dropna()
        fat_col = df["body_fat"].dropna()
        
        if weight_col.empty:
            return {"total_days": 0}
        
        first_weight = weight_col.iloc[0]
        last_weight = weight_col.iloc[-1]
        change = last_weight - first_weight
        change_pct = (change / first_weight * 100) if first_weight > 0 else 0
        
        summary = {
            "total_days": len(weight_col),
            "avg_weight": round(weight_col.mean(), 1),
            "first_weight": round(first_weight, 1),
            "last_weight": round(last_weight, 1),
            "change_kg": round(change, 1),
            "change_percent": round(change_pct, 2),
            "avg_body_fat": round(fat_col.mean(), 1) if not fat_col.empty else None
        }
        
        return summary
    
    def _analyze_trends(self, start_date: date, end_date: date) -> Dict[str, Any]:
        trends = {}
        
        metrics_to_analyze = [
            "sleep_total_minutes",
            "sleep_efficiency",
            "activity_steps",
            "activity_active_minutes",
            "hr_resting",
            "hr_variability",
            "weight_kg"
        ]
        
        for metric in metrics_to_analyze:
            trend = self.analyzer.analyze_trend(metric, start_date, end_date)
            if trend.get("sample_size", 0) >= 3:
                trends[metric] = trend
        
        return trends
    
    def _analyze_correlations(self, start_date: date, end_date: date) -> List[Dict[str, Any]]:
        correlations = self.analyzer.calculate_all_correlations(start_date, end_date)
        
        significant_correlations = [
            corr for corr in correlations
            if corr.get("significant", False) and abs(corr.get("correlation", 0) or 0) >= 0.4
        ]
        
        return significant_correlations[:10]
    
    def _generate_recommendations(self, summary: Dict[str, Any],
                                   trends: Dict[str, Any],
                                   correlations: List[Dict[str, Any]],
                                   start_date: date,
                                   end_date: date) -> List[Dict[str, Any]]:
        recommendations = []
        
        sleep_summ = summary.get("sleep", {})
        activity_summ = summary.get("activity", {})
        hr_summ = summary.get("heart_rate", {})
        weight_summ = summary.get("weight", {})
        
        if sleep_summ:
            avg_hours = sleep_summ.get("avg_total_hours")
            if avg_hours and avg_hours < 6.5:
                recommendations.append({
                    "category": "睡眠",
                    "priority": ReportPriority.HIGH.value,
                    "title": "增加睡眠时间",
                    "description": f"您本周平均睡眠时长仅为{avg_hours}小时，低于推荐的7-9小时。建议每晚提前30分钟上床，建立规律的睡眠作息。",
                    "action_items": [
                        "每天固定同一时间上床和起床",
                        "睡前1小时避免使用电子设备",
                        "创建安静、黑暗的睡眠环境"
                    ]
                })
            elif avg_hours and avg_hours > 9:
                recommendations.append({
                    "category": "睡眠",
                    "priority": ReportPriority.MEDIUM.value,
                    "title": "调整睡眠时间",
                    "description": f"您本周平均睡眠时长为{avg_hours}小时，略长于推荐范围。过长的睡眠可能影响日间精力。建议保持7-8小时的睡眠。",
                    "action_items": [
                        "设置固定的起床时间",
                        "白天增加户外活动时间",
                        "避免白天长时间小睡"
                    ]
                })
            
            avg_efficiency = sleep_summ.get("avg_efficiency")
            if avg_efficiency and avg_efficiency < 80:
                recommendations.append({
                    "category": "睡眠",
                    "priority": ReportPriority.HIGH.value,
                    "title": "提高睡眠质量",
                    "description": f"您的睡眠效率为{avg_efficiency}%，低于理想值。睡眠效率低意味着夜间醒来较多或入睡困难。",
                    "action_items": [
                        "避免睡前摄入咖啡因",
                        "优化卧室温度（建议18-22°C）",
                        "考虑进行睡前放松活动"
                    ]
                })
        
        if activity_summ:
            avg_steps = activity_summ.get("avg_steps")
            steps_goal_days = activity_summ.get("steps_goal_met_days", 0)
            total_days = activity_summ.get("total_days", 7)
            
            if avg_steps and avg_steps < 6000:
                recommendations.append({
                    "category": "运动",
                    "priority": ReportPriority.HIGH.value,
                    "title": "增加日常活动量",
                    "description": f"您本周平均步数为{int(avg_steps)}步，低于推荐的每日8000步目标。增加活动量对心血管健康和睡眠质量都有积极影响。",
                    "action_items": [
                        "每天多走1000步，逐步增加",
                        "利用通勤或午休时间散步",
                        "尝试在通话时走动"
                    ]
                })
            
            if total_days > 0 and steps_goal_days < total_days * 0.5:
                recommendations.append({
                    "category": "运动",
                    "priority": ReportPriority.MEDIUM.value,
                    "title": "建立规律运动习惯",
                    "description": f"本周只有{steps_goal_days}天达到8000步目标，建议每周至少5天进行中等强度活动。",
                    "action_items": [
                        "将运动时间加入日程表",
                        "找到喜欢的运动方式（步行、骑车、游泳等）",
                        "考虑使用运动追踪应用"
                    ]
                })
        
        if hr_summ:
            avg_resting = hr_summ.get("avg_resting_hr")
            high_days = hr_summ.get("high_resting_days", 0)
            
            if avg_resting and avg_resting > 80:
                recommendations.append({
                    "category": "心率",
                    "priority": ReportPriority.HIGH.value,
                    "title": "关注静息心率偏高",
                    "description": f"您的平均静息心率为{avg_resting} BPM，偏高。持续偏高的静息心率可能与压力、睡眠不足或健康状况有关。",
                    "action_items": [
                        "监测心率变化规律",
                        "尝试深呼吸或冥想减压",
                        "如持续偏高建议咨询医生"
                    ]
                })
            elif avg_resting and avg_resting < 50:
                recommendations.append({
                    "category": "心率",
                    "priority": ReportPriority.MEDIUM.value,
                    "title": "静息心率偏低",
                    "description": f"您的平均静息心率为{avg_resting} BPM，略低。对于经常运动的人来说这可能是正常的，但如伴有头晕等症状请咨询医生。",
                    "action_items": [
                        "观察是否有不适症状",
                        "定期监测心率变化",
                        "必要时就医检查"
                    ]
                })
        
        if weight_summ and weight_summ.get("total_days", 0) > 1:
            change_pct = weight_summ.get("change_percent", 0)
            
            if abs(change_pct) > 2:
                if change_pct > 0:
                    recommendations.append({
                        "category": "体重",
                        "priority": ReportPriority.MEDIUM.value,
                        "title": "体重呈上升趋势",
                        "description": f"本周体重上升了{abs(change_pct)}%。短期小幅波动是正常的，但持续上升可能需要关注饮食和运动平衡。",
                        "action_items": [
                            "记录每日饮食摄入",
                            "增加日常活动量",
                            "关注营养均衡"
                        ]
                    })
                else:
                    recommendations.append({
                        "category": "体重",
                        "priority": ReportPriority.MEDIUM.value,
                        "title": "体重呈下降趋势",
                        "description": f"本周体重下降了{abs(change_pct)}%。如果是有意减重，这是好的趋势。如果是无意下降，请关注是否有其他不适。",
                        "action_items": [
                            "确认是否为有意减重",
                            "保证营养摄入充足",
                            "如持续快速下降建议就医"
                        ]
                    })
        
        for corr in correlations:
            corr_value = corr.get("correlation", 0)
            if corr_value is None:
                continue
            
            metric1 = corr["metric1"]
            metric2 = corr["metric2"]
            is_positive = corr_value > 0
            
            if metric1 == "sleep_total_minutes" and metric2 == "hr_resting":
                if is_positive:
                    recommendations.append({
                        "category": "关联性",
                        "priority": ReportPriority.MEDIUM.value,
                        "title": "睡眠与心率的特殊关联",
                        "description": f"数据显示睡眠时长增加时，静息心率反而上升（相关系数{corr_value}）。这与通常预期相反，可能说明睡眠质量存在问题。",
                        "action_items": [
                            "关注睡眠质量而非仅仅时长",
                            "记录睡眠时的感受",
                            "考虑改善睡眠环境"
                        ]
                    })
                else:
                    recommendations.append({
                        "category": "关联性",
                        "priority": ReportPriority.MEDIUM.value,
                        "title": "发现睡眠与心率的有益关联",
                        "description": f"数据显示睡眠时长增加时，次日静息心率下降（相关系数{corr_value}）。这是一个积极的发现，说明充足睡眠对心血管健康有益。",
                        "action_items": [
                            "继续保持充足睡眠",
                            "观察这种关联的稳定性",
                            "关注睡眠质量的影响"
                        ]
                    })
            
            if metric1 == "activity_steps" and metric2 == "hr_resting":
                if not is_positive:
                    recommendations.append({
                        "category": "关联性",
                        "priority": ReportPriority.MEDIUM.value,
                        "title": "运动对心率的积极影响",
                        "description": f"数据显示步数增加时，静息心率降低（相关系数{corr_value}）。这是运动改善心血管健康的积极信号。",
                        "action_items": [
                            "继续保持运动习惯",
                            "尝试增加运动强度",
                            "观察长期效果"
                        ]
                    })
        
        if not recommendations:
            recommendations.append({
                "category": "整体",
                "priority": ReportPriority.LOW.value,
                "title": "继续保持健康习惯",
                "description": "您的各项健康指标均在理想范围内。请继续保持当前的健康生活方式。",
                "action_items": [
                    "保持规律作息",
                    "持续监测健康数据",
                    "关注身体感受"
                ]
            })
        
        priority_order = {
            ReportPriority.HIGH.value: 0,
            ReportPriority.MEDIUM.value: 1,
            ReportPriority.LOW.value: 2
        }
        
        recommendations.sort(key=lambda x: priority_order.get(x.get("priority", 2), 2))
        
        return recommendations
    
    def _generate_raw_data_summary(self, start_date: date, end_date: date) -> Dict[str, Any]:
        df = self.analyzer.get_combined_metrics(start_date, end_date)
        
        if df.empty:
            return {}
        
        df["date"] = df["date"].astype(str)
        
        return {
            "columns": list(df.columns),
            "row_count": len(df),
            "date_range": {
                "start": df["date"].iloc[0] if not df.empty else None,
                "end": df["date"].iloc[-1] if not df.empty else None
            }
        }
    
    def get_report_as_text(self, report: WeeklyReport) -> str:
        lines = []
        lines.append("=" * 60)
        lines.append("                个人健康周报")
        lines.append("=" * 60)
        lines.append(f"报告周期: {report.start_date} 至 {report.end_date}")
        lines.append(f"生成时间: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")
        
        summary = report.summary
        if "period" in summary:
            lines.append("-" * 60)
            lines.append("一、数据概览")
            lines.append("-" * 60)
            
            sleep = summary.get("sleep", {})
            if sleep:
                lines.append("\n【睡眠数据】")
                lines.append(f"  平均睡眠时长: {sleep.get('avg_total_hours', 'N/A')} 小时")
                lines.append(f"  平均睡眠效率: {sleep.get('avg_efficiency', 'N/A')}%")
                lines.append(f"  良好睡眠天数: {sleep.get('good_sleep_days', 0)} 天")
            
            activity = summary.get("activity", {})
            if activity:
                lines.append("\n【活动数据】")
                lines.append(f"  平均每日步数: {activity.get('avg_steps', 'N/A')} 步")
                lines.append(f"  平均活动分钟: {activity.get('avg_active_minutes', 'N/A')} 分钟")
                lines.append(f"  步数达标天数: {activity.get('steps_goal_met_days', 0)} 天")
            
            hr = summary.get("heart_rate", {})
            if hr:
                lines.append("\n【心率数据】")
                lines.append(f"  平均静息心率: {hr.get('avg_resting_hr', 'N/A')} BPM")
                lines.append(f"  平均心率变异性: {hr.get('avg_hrv', 'N/A')} ms")
                lines.append(f"  理想心率天数: {hr.get('optimal_resting_days', 0)} 天")
            
            weight = summary.get("weight", {})
            if weight and weight.get("total_days", 0) > 0:
                lines.append("\n【体重数据】")
                lines.append(f"  平均体重: {weight.get('avg_weight', 'N/A')} kg")
                lines.append(f"  本周变化: {weight.get('change_kg', 'N/A')} kg ({weight.get('change_percent', 'N/A')}%)")
        
        if report.correlations:
            lines.append("\n" + "-" * 60)
            lines.append("二、关键关联发现")
            lines.append("-" * 60)
            
            metric_names = {
                "sleep_total_minutes": "总睡眠时长",
                "sleep_deep_minutes": "深度睡眠",
                "sleep_efficiency": "睡眠效率",
                "hr_resting": "静息心率",
                "hr_variability": "心率变异性",
                "activity_steps": "步数",
                "activity_active_minutes": "活动分钟数",
                "activity_calories": "消耗卡路里",
                "weight_kg": "体重"
            }
            
            for i, corr in enumerate(report.correlations[:5], 1):
                m1 = metric_names.get(corr["metric1"], corr["metric1"])
                m2 = metric_names.get(corr["metric2"], corr["metric2"])
                corr_val = corr.get("correlation", 0)
                sign = "正相关" if corr_val > 0 else "负相关"
                analysis_type = corr.get("analysis_type", "同期")
                
                lines.append(f"\n发现 {i}:")
                lines.append(f"  指标: {m1} 与 {m2}")
                lines.append(f"  相关系数: {corr_val} ({sign})")
                lines.append(f"  分析类型: {analysis_type}")
                lines.append(f"  统计显著性: {'显著' if corr.get('significant') else '不显著'}")
        
        if report.recommendations:
            lines.append("\n" + "-" * 60)
            lines.append("三、个性化建议")
            lines.append("-" * 60)
            
            for i, rec in enumerate(report.recommendations[:5], 1):
                lines.append(f"\n建议 {i} [{rec.get('priority', '')} - {rec.get('category', '')}]")
                lines.append(f"  标题: {rec.get('title', '')}")
                lines.append(f"  描述: {rec.get('description', '')}")
                
                actions = rec.get("action_items", [])
                if actions:
                    lines.append("  行动建议:")
                    for j, action in enumerate(actions, 1):
                        lines.append(f"    {j}. {action}")
        
        lines.append("\n" + "=" * 60)
        lines.append("报告结束")
        lines.append("=" * 60)
        
        return "\n".join(lines)
