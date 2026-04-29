import os
import json
from datetime import date, datetime, timedelta
from typing import Optional, List, TypeVar, Type, Dict, Any
from contextlib import contextmanager

from sqlalchemy import create_engine, Column, Integer, Float, String, Date, DateTime, Text, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship

from models import (
    SleepRecord, ActivityRecord, HeartRateRecord, 
    WeightRecord, HealthInsight, WeeklyReport
)

Base = declarative_base()
T = TypeVar('T')


class SleepTable(Base):
    __tablename__ = "sleep_records"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    record_date = Column(Date, unique=True, nullable=False, index=True)
    bed_time = Column(DateTime, nullable=True)
    wake_time = Column(DateTime, nullable=True)
    total_minutes = Column(Float, nullable=True)
    deep_minutes = Column(Float, nullable=True)
    rem_minutes = Column(Float, nullable=True)
    light_minutes = Column(Float, nullable=True)
    awake_minutes = Column(Float, nullable=True)
    sleep_efficiency = Column(Float, nullable=True)
    source = Column(String(50), default="manual")
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class ActivityTable(Base):
    __tablename__ = "activity_records"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    record_date = Column(Date, unique=True, nullable=False, index=True)
    steps = Column(Integer, nullable=True)
    active_minutes = Column(Float, nullable=True)
    calories_burned = Column(Float, nullable=True)
    distance_km = Column(Float, nullable=True)
    floors_climbed = Column(Integer, nullable=True)
    activity_type = Column(String(100), nullable=True)
    source = Column(String(50), default="manual")
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class HeartRateTable(Base):
    __tablename__ = "heart_rate_records"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    record_date = Column(Date, unique=True, nullable=False, index=True)
    resting_hr = Column(Integer, nullable=True)
    avg_hr = Column(Integer, nullable=True)
    max_hr = Column(Integer, nullable=True)
    min_hr = Column(Integer, nullable=True)
    hr_variability = Column(Float, nullable=True)
    source = Column(String(50), default="manual")
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class WeightTable(Base):
    __tablename__ = "weight_records"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    record_date = Column(Date, unique=True, nullable=False, index=True)
    weight_kg = Column(Float, nullable=True)
    body_fat_percent = Column(Float, nullable=True)
    bmi = Column(Float, nullable=True)
    muscle_mass_kg = Column(Float, nullable=True)
    source = Column(String(50), default="manual")
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class HealthInsightTable(Base):
    __tablename__ = "health_insights"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    insight_date = Column(Date, nullable=False, index=True)
    category = Column(String(100), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    related_metrics_json = Column(Text, nullable=True)
    correlation_score = Column(Float, nullable=True)
    trend = Column(String(50), nullable=False)
    source = Column(String(50), default="analysis")
    created_at = Column(DateTime, default=datetime.now)


class WeeklyReportTable(Base):
    __tablename__ = "weekly_reports"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    report_id = Column(String(100), unique=True, nullable=False, index=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    generated_at = Column(DateTime, default=datetime.now)
    summary_json = Column(Text, nullable=False)
    trends_json = Column(Text, nullable=False)
    correlations_json = Column(Text, nullable=False)
    recommendations_json = Column(Text, nullable=False)
    raw_data_summary_json = Column(Text, nullable=True)


class DatabaseManager:
    def __init__(self, db_path: str = None):
        if db_path is None:
            db_path = os.path.join(os.path.dirname(__file__), "health_data.db")
        
        self.db_path = db_path
        self.engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
    
    @contextmanager
    def get_session(self):
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    
    def _dict_to_json(self, data: Optional[Dict[str, Any]]) -> str:
        if data is None:
            return None
        return json.dumps(data, ensure_ascii=False, default=str)
    
    def _json_to_dict(self, json_str: Optional[str]) -> Optional[Dict[str, Any]]:
        if json_str is None:
            return None
        return json.loads(json_str)
    
    def save_sleep_record(self, record: SleepRecord) -> None:
        with self.get_session() as session:
            existing = session.query(SleepTable).filter_by(record_date=record.record_date).first()
            
            if existing:
                existing.bed_time = record.bed_time
                existing.wake_time = record.wake_time
                existing.total_minutes = record.total_minutes
                existing.deep_minutes = record.deep_minutes
                existing.rem_minutes = record.rem_minutes
                existing.light_minutes = record.light_minutes
                existing.awake_minutes = record.awake_minutes
                existing.sleep_efficiency = record.sleep_efficiency
                existing.source = record.source
                existing.metadata_json = self._dict_to_json(record.metadata)
            else:
                db_record = SleepTable(
                    record_date=record.record_date,
                    bed_time=record.bed_time,
                    wake_time=record.wake_time,
                    total_minutes=record.total_minutes,
                    deep_minutes=record.deep_minutes,
                    rem_minutes=record.rem_minutes,
                    light_minutes=record.light_minutes,
                    awake_minutes=record.awake_minutes,
                    sleep_efficiency=record.sleep_efficiency,
                    source=record.source,
                    metadata_json=self._dict_to_json(record.metadata)
                )
                session.add(db_record)
    
    def get_sleep_records(self, start_date: Optional[date] = None, 
                          end_date: Optional[date] = None) -> List[SleepRecord]:
        with self.get_session() as session:
            query = session.query(SleepTable)
            
            if start_date:
                query = query.filter(SleepTable.record_date >= start_date)
            if end_date:
                query = query.filter(SleepTable.record_date <= end_date)
            
            query = query.order_by(SleepTable.record_date)
            
            records = []
            for db_rec in query.all():
                records.append(SleepRecord(
                    record_date=db_rec.record_date,
                    bed_time=db_rec.bed_time,
                    wake_time=db_rec.wake_time,
                    total_minutes=db_rec.total_minutes,
                    deep_minutes=db_rec.deep_minutes,
                    rem_minutes=db_rec.rem_minutes,
                    light_minutes=db_rec.light_minutes,
                    awake_minutes=db_rec.awake_minutes,
                    sleep_efficiency=db_rec.sleep_efficiency,
                    source=db_rec.source,
                    metadata=self._json_to_dict(db_rec.metadata_json)
                ))
            return records
    
    def save_activity_record(self, record: ActivityRecord) -> None:
        with self.get_session() as session:
            existing = session.query(ActivityTable).filter_by(record_date=record.record_date).first()
            
            if existing:
                existing.steps = record.steps
                existing.active_minutes = record.active_minutes
                existing.calories_burned = record.calories_burned
                existing.distance_km = record.distance_km
                existing.floors_climbed = record.floors_climbed
                existing.activity_type = record.activity_type
                existing.source = record.source
                existing.metadata_json = self._dict_to_json(record.metadata)
            else:
                db_record = ActivityTable(
                    record_date=record.record_date,
                    steps=record.steps,
                    active_minutes=record.active_minutes,
                    calories_burned=record.calories_burned,
                    distance_km=record.distance_km,
                    floors_climbed=record.floors_climbed,
                    activity_type=record.activity_type,
                    source=record.source,
                    metadata_json=self._dict_to_json(record.metadata)
                )
                session.add(db_record)
    
    def get_activity_records(self, start_date: Optional[date] = None,
                             end_date: Optional[date] = None) -> List[ActivityRecord]:
        with self.get_session() as session:
            query = session.query(ActivityTable)
            
            if start_date:
                query = query.filter(ActivityTable.record_date >= start_date)
            if end_date:
                query = query.filter(ActivityTable.record_date <= end_date)
            
            query = query.order_by(ActivityTable.record_date)
            
            records = []
            for db_rec in query.all():
                records.append(ActivityRecord(
                    record_date=db_rec.record_date,
                    steps=db_rec.steps,
                    active_minutes=db_rec.active_minutes,
                    calories_burned=db_rec.calories_burned,
                    distance_km=db_rec.distance_km,
                    floors_climbed=db_rec.floors_climbed,
                    activity_type=db_rec.activity_type,
                    source=db_rec.source,
                    metadata=self._json_to_dict(db_rec.metadata_json)
                ))
            return records
    
    def save_heart_rate_record(self, record: HeartRateRecord) -> None:
        with self.get_session() as session:
            existing = session.query(HeartRateTable).filter_by(record_date=record.record_date).first()
            
            if existing:
                existing.resting_hr = record.resting_hr
                existing.avg_hr = record.avg_hr
                existing.max_hr = record.max_hr
                existing.min_hr = record.min_hr
                existing.hr_variability = record.hr_variability
                existing.source = record.source
                existing.metadata_json = self._dict_to_json(record.metadata)
            else:
                db_record = HeartRateTable(
                    record_date=record.record_date,
                    resting_hr=record.resting_hr,
                    avg_hr=record.avg_hr,
                    max_hr=record.max_hr,
                    min_hr=record.min_hr,
                    hr_variability=record.hr_variability,
                    source=record.source,
                    metadata_json=self._dict_to_json(record.metadata)
                )
                session.add(db_record)
    
    def get_heart_rate_records(self, start_date: Optional[date] = None,
                               end_date: Optional[date] = None) -> List[HeartRateRecord]:
        with self.get_session() as session:
            query = session.query(HeartRateTable)
            
            if start_date:
                query = query.filter(HeartRateTable.record_date >= start_date)
            if end_date:
                query = query.filter(HeartRateTable.record_date <= end_date)
            
            query = query.order_by(HeartRateTable.record_date)
            
            records = []
            for db_rec in query.all():
                records.append(HeartRateRecord(
                    record_date=db_rec.record_date,
                    resting_hr=db_rec.resting_hr,
                    avg_hr=db_rec.avg_hr,
                    max_hr=db_rec.max_hr,
                    min_hr=db_rec.min_hr,
                    hr_variability=db_rec.hr_variability,
                    source=db_rec.source,
                    metadata=self._json_to_dict(db_rec.metadata_json)
                ))
            return records
    
    def save_weight_record(self, record: WeightRecord) -> None:
        with self.get_session() as session:
            existing = session.query(WeightTable).filter_by(record_date=record.record_date).first()
            
            if existing:
                existing.weight_kg = record.weight_kg
                existing.body_fat_percent = record.body_fat_percent
                existing.bmi = record.bmi
                existing.muscle_mass_kg = record.muscle_mass_kg
                existing.source = record.source
                existing.metadata_json = self._dict_to_json(record.metadata)
            else:
                db_record = WeightTable(
                    record_date=record.record_date,
                    weight_kg=record.weight_kg,
                    body_fat_percent=record.body_fat_percent,
                    bmi=record.bmi,
                    muscle_mass_kg=record.muscle_mass_kg,
                    source=record.source,
                    metadata_json=self._dict_to_json(record.metadata)
                )
                session.add(db_record)
    
    def get_weight_records(self, start_date: Optional[date] = None,
                           end_date: Optional[date] = None) -> List[WeightRecord]:
        with self.get_session() as session:
            query = session.query(WeightTable)
            
            if start_date:
                query = query.filter(WeightTable.record_date >= start_date)
            if end_date:
                query = query.filter(WeightTable.record_date <= end_date)
            
            query = query.order_by(WeightTable.record_date)
            
            records = []
            for db_rec in query.all():
                records.append(WeightRecord(
                    record_date=db_rec.record_date,
                    weight_kg=db_rec.weight_kg,
                    body_fat_percent=db_rec.body_fat_percent,
                    bmi=db_rec.bmi,
                    muscle_mass_kg=db_rec.muscle_mass_kg,
                    source=db_rec.source,
                    metadata=self._json_to_dict(db_rec.metadata_json)
                ))
            return records
    
    def save_health_insight(self, insight: HealthInsight) -> None:
        with self.get_session() as session:
            db_insight = HealthInsightTable(
                insight_date=insight.insight_date,
                category=insight.category,
                title=insight.title,
                description=insight.description,
                related_metrics_json=self._dict_to_json({"metrics": insight.related_metrics}),
                correlation_score=insight.correlation_score,
                trend=insight.trend,
                source=insight.source,
                created_at=insight.created_at or datetime.now()
            )
            session.add(db_insight)
    
    def save_weekly_report(self, report: WeeklyReport) -> None:
        with self.get_session() as session:
            existing = session.query(WeeklyReportTable).filter_by(report_id=report.report_id).first()
            
            if existing:
                existing.start_date = report.start_date
                existing.end_date = report.end_date
                existing.generated_at = report.generated_at
                existing.summary_json = self._dict_to_json(report.summary)
                existing.trends_json = self._dict_to_json(report.trends)
                existing.correlations_json = self._dict_to_json(report.correlations)
                existing.recommendations_json = self._dict_to_json(report.recommendations)
                existing.raw_data_summary_json = self._dict_to_json(report.raw_data_summary)
            else:
                db_report = WeeklyReportTable(
                    report_id=report.report_id,
                    start_date=report.start_date,
                    end_date=report.end_date,
                    generated_at=report.generated_at,
                    summary_json=self._dict_to_json(report.summary),
                    trends_json=self._dict_to_json(report.trends),
                    correlations_json=self._dict_to_json(report.correlations),
                    recommendations_json=self._dict_to_json(report.recommendations),
                    raw_data_summary_json=self._dict_to_json(report.raw_data_summary)
                )
                session.add(db_report)
    
    def get_weekly_reports(self, limit: int = 10) -> List[WeeklyReport]:
        with self.get_session() as session:
            query = session.query(WeeklyReportTable).order_by(
                WeeklyReportTable.generated_at.desc()
            ).limit(limit)
            
            reports = []
            for db_rep in query.all():
                reports.append(WeeklyReport(
                    report_id=db_rep.report_id,
                    start_date=db_rep.start_date,
                    end_date=db_rep.end_date,
                    generated_at=db_rep.generated_at,
                    summary=self._json_to_dict(db_rep.summary_json),
                    trends=self._json_to_dict(db_rep.trends_json),
                    correlations=self._json_to_dict(db_rep.correlations_json),
                    recommendations=self._json_to_dict(db_rep.recommendations_json),
                    raw_data_summary=self._json_to_dict(db_rep.raw_data_summary_json)
                ))
            return reports
