--
-- PostgreSQL database dump
--

\restrict nwaodn7FgfuTkKrlYvSpxp687plHMAip0tSS7ElPQbtkQi9r5kZ3lFw11NNth8v

-- Dumped from database version 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)
-- Dumped by pg_dump version 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: njt; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA njt;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: etl_log; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.etl_log (
    log_id integer NOT NULL,
    step text NOT NULL,
    rows_in bigint,
    rows_out bigint,
    note text,
    logged_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: etl_log_log_id_seq; Type: SEQUENCE; Schema: njt; Owner: -
--

CREATE SEQUENCE njt.etl_log_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: etl_log_log_id_seq; Type: SEQUENCE OWNED BY; Schema: njt; Owner: -
--

ALTER SEQUENCE njt.etl_log_log_id_seq OWNED BY njt.etl_log.log_id;


--
-- Name: event_windows; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.event_windows (
    event_id integer NOT NULL,
    station_id integer NOT NULL,
    league text NOT NULL,
    win_start_local timestamp without time zone NOT NULL,
    win_end_local timestamp without time zone NOT NULL,
    CONSTRAINT event_windows_check CHECK ((win_end_local > win_start_local))
);


--
-- Name: event_hours; Type: MATERIALIZED VIEW; Schema: njt; Owner: -
--

CREATE MATERIALIZED VIEW njt.event_hours AS
 SELECT h AS hour_local,
    count(DISTINCT event_id) AS n_events,
    bool_or((league = 'NFL'::text)) AS nfl,
    bool_or((league = 'NHL'::text)) AS nhl,
    bool_or((league = 'NBA'::text)) AS nba
   FROM ( SELECT DISTINCT event_windows.event_id,
            event_windows.league,
            generate_series(date_trunc('hour'::text, event_windows.win_start_local), event_windows.win_end_local, '01:00:00'::interval) AS h
           FROM njt.event_windows) x
  GROUP BY h
  WITH NO DATA;


--
-- Name: events; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.events (
    event_id integer NOT NULL,
    league text NOT NULL,
    source_game_id text NOT NULL,
    season text NOT NULL,
    game_type text NOT NULL,
    venue_id smallint NOT NULL,
    home_team text NOT NULL,
    away_team text NOT NULL,
    start_utc timestamp with time zone NOT NULL,
    CONSTRAINT events_league_check CHECK ((league = ANY (ARRAY['NFL'::text, 'NHL'::text, 'NBA'::text])))
);


--
-- Name: events_event_id_seq; Type: SEQUENCE; Schema: njt; Owner: -
--

CREATE SEQUENCE njt.events_event_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: events_event_id_seq; Type: SEQUENCE OWNED BY; Schema: njt; Owner: -
--

ALTER SEQUENCE njt.events_event_id_seq OWNED BY njt.events.event_id;


--
-- Name: holidays; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.holidays (
    holiday_date date NOT NULL,
    holiday_name text NOT NULL
);


--
-- Name: invalid_trains; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.invalid_trains (
    invalid_id integer NOT NULL,
    service_date date NOT NULL,
    train_id text NOT NULL,
    reason text NOT NULL,
    source_file text NOT NULL
);


--
-- Name: invalid_trains_invalid_id_seq; Type: SEQUENCE; Schema: njt; Owner: -
--

CREATE SEQUENCE njt.invalid_trains_invalid_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: invalid_trains_invalid_id_seq; Type: SEQUENCE OWNED BY; Schema: njt; Owner: -
--

ALTER SEQUENCE njt.invalid_trains_invalid_id_seq OWNED BY njt.invalid_trains.invalid_id;


--
-- Name: lines; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.lines (
    line_id smallint NOT NULL,
    line_name text NOT NULL,
    raw_name text NOT NULL,
    official_code text
);


--
-- Name: lines_line_id_seq; Type: SEQUENCE; Schema: njt; Owner: -
--

CREATE SEQUENCE njt.lines_line_id_seq
    AS smallint
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: lines_line_id_seq; Type: SEQUENCE OWNED BY; Schema: njt; Owner: -
--

ALTER SEQUENCE njt.lines_line_id_seq OWNED BY njt.lines.line_id;


--
-- Name: njt_monthly_official; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.njt_monthly_official (
    year smallint NOT NULL,
    month smallint NOT NULL,
    scope text NOT NULL,
    scope_name text NOT NULL,
    on_time_trains integer,
    total_trains integer,
    otp_pct numeric(5,2),
    cancelled integer,
    CONSTRAINT njt_monthly_official_cancelled_check CHECK ((cancelled >= 0)),
    CONSTRAINT njt_monthly_official_month_check CHECK (((month >= 1) AND (month <= 12))),
    CONSTRAINT njt_monthly_official_on_time_trains_check CHECK ((on_time_trains >= 0)),
    CONSTRAINT njt_monthly_official_otp_pct_check CHECK (((otp_pct >= (0)::numeric) AND (otp_pct <= (100)::numeric))),
    CONSTRAINT njt_monthly_official_total_trains_check CHECK ((total_trains >= 0))
);


--
-- Name: staging_raw_stops; Type: TABLE; Schema: njt; Owner: -
--

CREATE UNLOGGED TABLE njt.staging_raw_stops (
    source_file text NOT NULL,
    date text,
    train_id text,
    stop_sequence text,
    from_name text,
    from_id text,
    to_name text,
    to_id text,
    scheduled_time text,
    actual_time text,
    delay_minutes text,
    status text,
    line text,
    type text
);


--
-- Name: station_aliases; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.station_aliases (
    alias text NOT NULL,
    station_id integer NOT NULL,
    source text NOT NULL
);


--
-- Name: stations; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stations (
    station_id integer NOT NULL,
    station_name text NOT NULL,
    ref_name text,
    match_method text DEFAULT 'unmatched'::text NOT NULL,
    match_score real,
    lat double precision,
    lon double precision,
    wx_station_code text,
    CONSTRAINT stations_lat_check CHECK (((lat >= (38.5)::double precision) AND (lat <= (41.5)::double precision))),
    CONSTRAINT stations_lon_check CHECK (((lon >= ('-76.0'::numeric)::double precision) AND (lon <= ('-73.5'::numeric)::double precision))),
    CONSTRAINT stations_match_method_check CHECK ((match_method = ANY (ARRAY['exact'::text, 'normalized'::text, 'fuzzy'::text, 'manual'::text, 'unmatched'::text]))),
    CONSTRAINT stations_match_score_check CHECK (((match_score >= (0)::double precision) AND (match_score <= (100)::double precision)))
);


--
-- Name: stops; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
)
PARTITION BY RANGE (service_date);


--
-- Name: trains; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.trains (
    train_run_id bigint NOT NULL,
    service_date date NOT NULL,
    train_id text NOT NULL,
    line_id smallint NOT NULL,
    origin_station_id integer NOT NULL,
    dest_station_id integer NOT NULL,
    n_stops smallint NOT NULL,
    first_sched_local timestamp without time zone NOT NULL,
    CONSTRAINT trains_n_stops_check CHECK ((n_stops >= 1))
);


--
-- Name: weather_hourly; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.weather_hourly (
    wx_station_code text NOT NULL,
    obs_utc timestamp with time zone NOT NULL,
    temp_c real,
    rhum_pct real,
    prcp_mm real,
    snwd_cm real,
    wdir_deg real,
    wspd_kmh real,
    wpgt_kmh real,
    pres_hpa real,
    cldc_okta real,
    coco smallint,
    CONSTRAINT weather_hourly_cldc_okta_check CHECK (((cldc_okta >= (0)::double precision) AND (cldc_okta <= (8)::double precision))),
    CONSTRAINT weather_hourly_coco_check CHECK (((coco >= 1) AND (coco <= 27))),
    CONSTRAINT weather_hourly_prcp_mm_check CHECK ((prcp_mm >= (0)::double precision)),
    CONSTRAINT weather_hourly_pres_hpa_check CHECK (((pres_hpa >= (900)::double precision) AND (pres_hpa <= (1100)::double precision))),
    CONSTRAINT weather_hourly_rhum_pct_check CHECK (((rhum_pct >= (0)::double precision) AND (rhum_pct <= (100)::double precision))),
    CONSTRAINT weather_hourly_snwd_cm_check CHECK ((snwd_cm >= (0)::double precision)),
    CONSTRAINT weather_hourly_temp_c_check CHECK (((temp_c >= ('-40'::integer)::double precision) AND (temp_c <= (50)::double precision))),
    CONSTRAINT weather_hourly_wdir_deg_check CHECK (((wdir_deg >= (0)::double precision) AND (wdir_deg <= (360)::double precision))),
    CONSTRAINT weather_hourly_wpgt_kmh_check CHECK ((wpgt_kmh >= (0)::double precision)),
    CONSTRAINT weather_hourly_wspd_kmh_check CHECK ((wspd_kmh >= (0)::double precision))
);


--
-- Name: weather_features; Type: MATERIALIZED VIEW; Schema: njt; Owner: -
--

CREATE MATERIALIZED VIEW njt.weather_features AS
 SELECT wx_station_code,
    obs_utc,
    temp_c,
    rhum_pct,
    prcp_mm,
    wspd_kmh,
    wpgt_kmh,
    coco,
    sum(prcp_mm) OVER w3 AS prcp_3h_mm,
    sum(prcp_mm) OVER w24 AS prcp_24h_mm,
    ((coco = ANY (ARRAY[14, 15, 16, 21, 22])) OR ((prcp_mm > (0)::double precision) AND (temp_c <= (1)::double precision))) AS snow_flag,
    (coco = ANY (ARRAY[10, 11, 12, 13, 19, 20])) AS freezing_rain_flag,
    ((prcp_mm > (0)::double precision) AND (temp_c > (1)::double precision)) AS rain_flag,
    (prcp_mm >= (4)::double precision) AS heavy_precip_flag,
    (temp_c >= (32)::double precision) AS heat_flag,
    (temp_c <= ('-7'::integer)::double precision) AS cold_flag,
    (wspd_kmh >= (40)::double precision) AS wind_flag
   FROM njt.weather_hourly
  WINDOW w3 AS (PARTITION BY wx_station_code ORDER BY obs_utc RANGE BETWEEN '02:00:00'::interval PRECEDING AND CURRENT ROW), w24 AS (PARTITION BY wx_station_code ORDER BY obs_utc RANGE BETWEEN '23:00:00'::interval PRECEDING AND CURRENT ROW)
  WITH NO DATA;


--
-- Name: stop_features; Type: MATERIALIZED VIEW; Schema: njt; Owner: -
--

CREATE MATERIALIZED VIEW njt.stop_features AS
 WITH station_events AS (
         SELECT DISTINCT s_1.service_date,
            s_1.train_run_id,
            s_1.stop_sequence
           FROM (njt.event_windows w
             JOIN njt.stops s_1 ON (((s_1.to_station_id = w.station_id) AND ((s_1.scheduled_local >= w.win_start_local) AND (s_1.scheduled_local <= w.win_end_local)))))
          WHERE (s_1.status <> 'cancelled'::text)
        )
 SELECT s.service_date,
    s.train_run_id,
    s.stop_sequence,
    t.line_id,
    s.to_station_id AS station_id,
    t.origin_station_id,
    t.dest_station_id,
    st.wx_station_code,
    (EXTRACT(hour FROM s.scheduled_local))::smallint AS hour,
    (EXTRACT(isodow FROM s.service_date))::smallint AS dow,
    (EXTRACT(month FROM s.service_date))::smallint AS month,
    (EXTRACT(isodow FROM s.service_date) >= (6)::numeric) AS is_weekend,
    (hol.holiday_date IS NOT NULL) AS is_holiday,
    ((EXTRACT(isodow FROM s.service_date) < (6)::numeric) AND (hol.holiday_date IS NULL) AND (((EXTRACT(hour FROM s.scheduled_local) >= (6)::numeric) AND (EXTRACT(hour FROM s.scheduled_local) <= (9)::numeric)) OR ((EXTRACT(hour FROM s.scheduled_local) >= (16)::numeric) AND (EXTRACT(hour FROM s.scheduled_local) <= (19)::numeric)))) AS is_peak,
    t.n_stops,
    (round(((s.stop_sequence)::numeric / (t.n_stops)::numeric), 3))::real AS trip_progress,
    ((EXTRACT(epoch FROM (s.scheduled_local - t.first_sched_local)) / (60)::numeric))::real AS minutes_into_trip,
    (t.dest_station_id IN ( SELECT stations.station_id
           FROM njt.stations
          WHERE (stations.station_name = ANY (ARRAY['New York Penn Station'::text, 'Hoboken'::text])))) AS toward_ny_hoboken,
    wf.temp_c,
    wf.rhum_pct,
    wf.prcp_mm,
    wf.prcp_3h_mm,
    wf.prcp_24h_mm,
    wf.wspd_kmh,
    wf.wpgt_kmh,
    wf.snow_flag,
    wf.freezing_rain_flag,
    wf.rain_flag,
    wf.heavy_precip_flag,
    wf.heat_flag,
    wf.cold_flag,
    wf.wind_flag,
    (se.train_run_id IS NOT NULL) AS event_at_station,
    (COALESCE(eh.n_events, (0)::bigint))::smallint AS events_any_venue,
    COALESCE(eh.nfl, false) AS nfl_window,
    COALESCE(eh.nhl, false) AS nhl_window,
    COALESCE(eh.nba, false) AS nba_window,
    (lag(s.delay_minutes) OVER (PARTITION BY s.train_run_id ORDER BY s.stop_sequence))::real AS prev_delay,
    (s.delay_minutes)::real AS delay_minutes,
    s.is_late5,
    s.is_late10,
    (s.status = 'estimated'::text) AS is_estimated
   FROM ((((((njt.stops s
     JOIN njt.trains t ON (((t.train_run_id = s.train_run_id) AND (t.service_date = s.service_date))))
     JOIN njt.stations st ON ((st.station_id = s.to_station_id)))
     LEFT JOIN njt.holidays hol ON ((hol.holiday_date = s.service_date)))
     LEFT JOIN njt.weather_features wf ON (((wf.wx_station_code = st.wx_station_code) AND (wf.obs_utc = s.sched_hour_utc))))
     LEFT JOIN station_events se ON (((se.service_date = s.service_date) AND (se.train_run_id = s.train_run_id) AND (se.stop_sequence = s.stop_sequence))))
     LEFT JOIN njt.event_hours eh ON ((eh.hour_local = date_trunc('hour'::text, s.scheduled_local))))
  WHERE (s.status <> 'cancelled'::text)
  WITH NO DATA;


--
-- Name: stops_2018_03; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_03 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2018_04; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_04 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2018_05; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_05 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2018_06; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_06 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2018_07; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_07 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2018_08; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_08 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2018_09; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_09 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2018_10; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_10 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2018_11; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_11 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2018_12; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2018_12 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_01; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_01 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_02; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_02 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_03; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_03 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_04; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_04 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_05; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_05 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_06; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_06 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_07; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_07 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_08; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_08 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_09; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_09 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_10; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_10 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_11; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_11 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2019_12; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2019_12 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2020_01; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2020_01 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2020_02; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2020_02 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2020_03; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2020_03 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2020_04; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2020_04 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: stops_2020_05; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.stops_2020_05 (
    service_date date NOT NULL,
    train_run_id bigint NOT NULL,
    stop_sequence smallint NOT NULL,
    from_station_id integer NOT NULL,
    to_station_id integer NOT NULL,
    scheduled_local timestamp without time zone NOT NULL,
    scheduled_utc timestamp with time zone NOT NULL,
    sched_hour_utc timestamp with time zone NOT NULL,
    actual_utc timestamp with time zone,
    delay_minutes numeric(7,2),
    status text NOT NULL,
    dst_flag text,
    is_late5 boolean GENERATED ALWAYS AS ((delay_minutes >= (5)::numeric)) STORED,
    is_late10 boolean GENERATED ALWAYS AS ((delay_minutes >= (10)::numeric)) STORED,
    CONSTRAINT stops_check CHECK (((status = 'cancelled'::text) OR ((actual_utc IS NOT NULL) AND (delay_minutes IS NOT NULL)))),
    CONSTRAINT stops_check1 CHECK (((scheduled_local >= (service_date)::timestamp without time zone) AND (scheduled_local < ((service_date)::timestamp without time zone + '30:00:00'::interval)))),
    CONSTRAINT stops_delay_minutes_check CHECK ((delay_minutes >= (0)::numeric)),
    CONSTRAINT stops_dst_flag_check CHECK ((dst_flag = ANY (ARRAY['ambiguous_first'::text, 'ambiguous_second'::text, 'nonexistent_shifted'::text]))),
    CONSTRAINT stops_status_check CHECK ((status = ANY (ARRAY['departed'::text, 'estimated'::text, 'cancelled'::text]))),
    CONSTRAINT stops_stop_sequence_check CHECK ((stop_sequence >= 1))
);


--
-- Name: trains_train_run_id_seq; Type: SEQUENCE; Schema: njt; Owner: -
--

CREATE SEQUENCE njt.trains_train_run_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: trains_train_run_id_seq; Type: SEQUENCE OWNED BY; Schema: njt; Owner: -
--

ALTER SEQUENCE njt.trains_train_run_id_seq OWNED BY njt.trains.train_run_id;


--
-- Name: venue_aliases; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.venue_aliases (
    alias text NOT NULL,
    venue_id smallint NOT NULL
);


--
-- Name: venue_station_map; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.venue_station_map (
    venue_id smallint NOT NULL,
    station_id integer NOT NULL,
    role text NOT NULL,
    walk_km real,
    CONSTRAINT venue_station_map_role_check CHECK ((role = ANY (ARRAY['primary'::text, 'transfer'::text])))
);


--
-- Name: venues; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.venues (
    venue_id smallint NOT NULL,
    venue_name text NOT NULL,
    city text NOT NULL,
    lat double precision NOT NULL,
    lon double precision NOT NULL
);


--
-- Name: venues_venue_id_seq; Type: SEQUENCE; Schema: njt; Owner: -
--

CREATE SEQUENCE njt.venues_venue_id_seq
    AS smallint
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: venues_venue_id_seq; Type: SEQUENCE OWNED BY; Schema: njt; Owner: -
--

ALTER SEQUENCE njt.venues_venue_id_seq OWNED BY njt.venues.venue_id;


--
-- Name: weather_stations; Type: TABLE; Schema: njt; Owner: -
--

CREATE TABLE njt.weather_stations (
    wx_station_code text NOT NULL,
    meteostat_id text NOT NULL,
    wx_name text NOT NULL,
    elevation_m real,
    lat double precision NOT NULL,
    lon double precision NOT NULL
);


--
-- Name: stops_2018_03; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_03 FOR VALUES FROM ('2018-03-01') TO ('2018-04-01');


--
-- Name: stops_2018_04; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_04 FOR VALUES FROM ('2018-04-01') TO ('2018-05-01');


--
-- Name: stops_2018_05; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_05 FOR VALUES FROM ('2018-05-01') TO ('2018-06-01');


--
-- Name: stops_2018_06; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_06 FOR VALUES FROM ('2018-06-01') TO ('2018-07-01');


--
-- Name: stops_2018_07; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_07 FOR VALUES FROM ('2018-07-01') TO ('2018-08-01');


--
-- Name: stops_2018_08; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_08 FOR VALUES FROM ('2018-08-01') TO ('2018-09-01');


--
-- Name: stops_2018_09; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_09 FOR VALUES FROM ('2018-09-01') TO ('2018-10-01');


--
-- Name: stops_2018_10; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_10 FOR VALUES FROM ('2018-10-01') TO ('2018-11-01');


--
-- Name: stops_2018_11; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_11 FOR VALUES FROM ('2018-11-01') TO ('2018-12-01');


--
-- Name: stops_2018_12; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2018_12 FOR VALUES FROM ('2018-12-01') TO ('2019-01-01');


--
-- Name: stops_2019_01; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_01 FOR VALUES FROM ('2019-01-01') TO ('2019-02-01');


--
-- Name: stops_2019_02; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_02 FOR VALUES FROM ('2019-02-01') TO ('2019-03-01');


--
-- Name: stops_2019_03; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_03 FOR VALUES FROM ('2019-03-01') TO ('2019-04-01');


--
-- Name: stops_2019_04; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_04 FOR VALUES FROM ('2019-04-01') TO ('2019-05-01');


--
-- Name: stops_2019_05; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_05 FOR VALUES FROM ('2019-05-01') TO ('2019-06-01');


--
-- Name: stops_2019_06; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_06 FOR VALUES FROM ('2019-06-01') TO ('2019-07-01');


--
-- Name: stops_2019_07; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_07 FOR VALUES FROM ('2019-07-01') TO ('2019-08-01');


--
-- Name: stops_2019_08; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_08 FOR VALUES FROM ('2019-08-01') TO ('2019-09-01');


--
-- Name: stops_2019_09; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_09 FOR VALUES FROM ('2019-09-01') TO ('2019-10-01');


--
-- Name: stops_2019_10; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_10 FOR VALUES FROM ('2019-10-01') TO ('2019-11-01');


--
-- Name: stops_2019_11; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_11 FOR VALUES FROM ('2019-11-01') TO ('2019-12-01');


--
-- Name: stops_2019_12; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2019_12 FOR VALUES FROM ('2019-12-01') TO ('2020-01-01');


--
-- Name: stops_2020_01; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2020_01 FOR VALUES FROM ('2020-01-01') TO ('2020-02-01');


--
-- Name: stops_2020_02; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2020_02 FOR VALUES FROM ('2020-02-01') TO ('2020-03-01');


--
-- Name: stops_2020_03; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2020_03 FOR VALUES FROM ('2020-03-01') TO ('2020-04-01');


--
-- Name: stops_2020_04; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2020_04 FOR VALUES FROM ('2020-04-01') TO ('2020-05-01');


--
-- Name: stops_2020_05; Type: TABLE ATTACH; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops ATTACH PARTITION njt.stops_2020_05 FOR VALUES FROM ('2020-05-01') TO ('2020-06-01');


--
-- Name: etl_log log_id; Type: DEFAULT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.etl_log ALTER COLUMN log_id SET DEFAULT nextval('njt.etl_log_log_id_seq'::regclass);


--
-- Name: events event_id; Type: DEFAULT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.events ALTER COLUMN event_id SET DEFAULT nextval('njt.events_event_id_seq'::regclass);


--
-- Name: invalid_trains invalid_id; Type: DEFAULT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.invalid_trains ALTER COLUMN invalid_id SET DEFAULT nextval('njt.invalid_trains_invalid_id_seq'::regclass);


--
-- Name: lines line_id; Type: DEFAULT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.lines ALTER COLUMN line_id SET DEFAULT nextval('njt.lines_line_id_seq'::regclass);


--
-- Name: trains train_run_id; Type: DEFAULT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.trains ALTER COLUMN train_run_id SET DEFAULT nextval('njt.trains_train_run_id_seq'::regclass);


--
-- Name: venues venue_id; Type: DEFAULT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.venues ALTER COLUMN venue_id SET DEFAULT nextval('njt.venues_venue_id_seq'::regclass);


--
-- Name: etl_log etl_log_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.etl_log
    ADD CONSTRAINT etl_log_pkey PRIMARY KEY (log_id);


--
-- Name: event_windows event_windows_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.event_windows
    ADD CONSTRAINT event_windows_pkey PRIMARY KEY (event_id, station_id);


--
-- Name: events events_league_source_game_id_key; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.events
    ADD CONSTRAINT events_league_source_game_id_key UNIQUE (league, source_game_id);


--
-- Name: events events_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.events
    ADD CONSTRAINT events_pkey PRIMARY KEY (event_id);


--
-- Name: holidays holidays_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.holidays
    ADD CONSTRAINT holidays_pkey PRIMARY KEY (holiday_date);


--
-- Name: invalid_trains invalid_trains_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.invalid_trains
    ADD CONSTRAINT invalid_trains_pkey PRIMARY KEY (invalid_id);


--
-- Name: lines lines_line_name_key; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.lines
    ADD CONSTRAINT lines_line_name_key UNIQUE (line_name);


--
-- Name: lines lines_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.lines
    ADD CONSTRAINT lines_pkey PRIMARY KEY (line_id);


--
-- Name: lines lines_raw_name_key; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.lines
    ADD CONSTRAINT lines_raw_name_key UNIQUE (raw_name);


--
-- Name: njt_monthly_official njt_monthly_official_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.njt_monthly_official
    ADD CONSTRAINT njt_monthly_official_pkey PRIMARY KEY (year, month, scope);


--
-- Name: station_aliases station_aliases_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.station_aliases
    ADD CONSTRAINT station_aliases_pkey PRIMARY KEY (alias);


--
-- Name: stations stations_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stations
    ADD CONSTRAINT stations_pkey PRIMARY KEY (station_id);


--
-- Name: stops stops_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops
    ADD CONSTRAINT stops_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_03 stops_2018_03_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_03
    ADD CONSTRAINT stops_2018_03_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_04 stops_2018_04_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_04
    ADD CONSTRAINT stops_2018_04_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_05 stops_2018_05_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_05
    ADD CONSTRAINT stops_2018_05_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_06 stops_2018_06_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_06
    ADD CONSTRAINT stops_2018_06_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_07 stops_2018_07_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_07
    ADD CONSTRAINT stops_2018_07_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_08 stops_2018_08_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_08
    ADD CONSTRAINT stops_2018_08_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_09 stops_2018_09_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_09
    ADD CONSTRAINT stops_2018_09_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_10 stops_2018_10_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_10
    ADD CONSTRAINT stops_2018_10_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_11 stops_2018_11_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_11
    ADD CONSTRAINT stops_2018_11_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2018_12 stops_2018_12_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2018_12
    ADD CONSTRAINT stops_2018_12_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_01 stops_2019_01_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_01
    ADD CONSTRAINT stops_2019_01_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_02 stops_2019_02_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_02
    ADD CONSTRAINT stops_2019_02_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_03 stops_2019_03_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_03
    ADD CONSTRAINT stops_2019_03_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_04 stops_2019_04_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_04
    ADD CONSTRAINT stops_2019_04_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_05 stops_2019_05_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_05
    ADD CONSTRAINT stops_2019_05_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_06 stops_2019_06_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_06
    ADD CONSTRAINT stops_2019_06_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_07 stops_2019_07_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_07
    ADD CONSTRAINT stops_2019_07_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_08 stops_2019_08_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_08
    ADD CONSTRAINT stops_2019_08_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_09 stops_2019_09_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_09
    ADD CONSTRAINT stops_2019_09_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_10 stops_2019_10_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_10
    ADD CONSTRAINT stops_2019_10_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_11 stops_2019_11_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_11
    ADD CONSTRAINT stops_2019_11_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2019_12 stops_2019_12_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2019_12
    ADD CONSTRAINT stops_2019_12_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2020_01 stops_2020_01_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2020_01
    ADD CONSTRAINT stops_2020_01_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2020_02 stops_2020_02_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2020_02
    ADD CONSTRAINT stops_2020_02_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2020_03 stops_2020_03_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2020_03
    ADD CONSTRAINT stops_2020_03_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2020_04 stops_2020_04_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2020_04
    ADD CONSTRAINT stops_2020_04_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: stops_2020_05 stops_2020_05_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stops_2020_05
    ADD CONSTRAINT stops_2020_05_pkey PRIMARY KEY (service_date, train_run_id, stop_sequence);


--
-- Name: trains trains_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.trains
    ADD CONSTRAINT trains_pkey PRIMARY KEY (train_run_id);


--
-- Name: trains trains_service_date_train_id_key; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.trains
    ADD CONSTRAINT trains_service_date_train_id_key UNIQUE (service_date, train_id);


--
-- Name: venue_aliases venue_aliases_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.venue_aliases
    ADD CONSTRAINT venue_aliases_pkey PRIMARY KEY (alias);


--
-- Name: venue_station_map venue_station_map_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.venue_station_map
    ADD CONSTRAINT venue_station_map_pkey PRIMARY KEY (venue_id, station_id);


--
-- Name: venues venues_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.venues
    ADD CONSTRAINT venues_pkey PRIMARY KEY (venue_id);


--
-- Name: venues venues_venue_name_key; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.venues
    ADD CONSTRAINT venues_venue_name_key UNIQUE (venue_name);


--
-- Name: weather_hourly weather_hourly_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.weather_hourly
    ADD CONSTRAINT weather_hourly_pkey PRIMARY KEY (wx_station_code, obs_utc);


--
-- Name: weather_stations weather_stations_meteostat_id_key; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.weather_stations
    ADD CONSTRAINT weather_stations_meteostat_id_key UNIQUE (meteostat_id);


--
-- Name: weather_stations weather_stations_pkey; Type: CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.weather_stations
    ADD CONSTRAINT weather_stations_pkey PRIMARY KEY (wx_station_code);


--
-- Name: event_hours_hour_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE UNIQUE INDEX event_hours_hour_local_idx ON njt.event_hours USING btree (hour_local);


--
-- Name: ix_events_venue_time; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX ix_events_venue_time ON njt.events USING btree (venue_id, start_utc);


--
-- Name: ix_stops_sched_hour; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX ix_stops_sched_hour ON ONLY njt.stops USING btree (sched_hour_utc);


--
-- Name: ix_stops_station_time; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX ix_stops_station_time ON ONLY njt.stops USING btree (to_station_id, scheduled_local);


--
-- Name: ix_stops_train; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX ix_stops_train ON ONLY njt.stops USING btree (train_run_id);


--
-- Name: ix_trains_line_date; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX ix_trains_line_date ON njt.trains USING btree (line_id, service_date);


--
-- Name: stop_features_service_date_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stop_features_service_date_idx ON njt.stop_features USING btree (service_date);


--
-- Name: stops_2018_03_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_03_sched_hour_utc_idx ON njt.stops_2018_03 USING btree (sched_hour_utc);


--
-- Name: stops_2018_03_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_03_to_station_id_scheduled_local_idx ON njt.stops_2018_03 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_03_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_03_train_run_id_idx ON njt.stops_2018_03 USING btree (train_run_id);


--
-- Name: stops_2018_04_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_04_sched_hour_utc_idx ON njt.stops_2018_04 USING btree (sched_hour_utc);


--
-- Name: stops_2018_04_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_04_to_station_id_scheduled_local_idx ON njt.stops_2018_04 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_04_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_04_train_run_id_idx ON njt.stops_2018_04 USING btree (train_run_id);


--
-- Name: stops_2018_05_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_05_sched_hour_utc_idx ON njt.stops_2018_05 USING btree (sched_hour_utc);


--
-- Name: stops_2018_05_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_05_to_station_id_scheduled_local_idx ON njt.stops_2018_05 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_05_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_05_train_run_id_idx ON njt.stops_2018_05 USING btree (train_run_id);


--
-- Name: stops_2018_06_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_06_sched_hour_utc_idx ON njt.stops_2018_06 USING btree (sched_hour_utc);


--
-- Name: stops_2018_06_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_06_to_station_id_scheduled_local_idx ON njt.stops_2018_06 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_06_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_06_train_run_id_idx ON njt.stops_2018_06 USING btree (train_run_id);


--
-- Name: stops_2018_07_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_07_sched_hour_utc_idx ON njt.stops_2018_07 USING btree (sched_hour_utc);


--
-- Name: stops_2018_07_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_07_to_station_id_scheduled_local_idx ON njt.stops_2018_07 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_07_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_07_train_run_id_idx ON njt.stops_2018_07 USING btree (train_run_id);


--
-- Name: stops_2018_08_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_08_sched_hour_utc_idx ON njt.stops_2018_08 USING btree (sched_hour_utc);


--
-- Name: stops_2018_08_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_08_to_station_id_scheduled_local_idx ON njt.stops_2018_08 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_08_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_08_train_run_id_idx ON njt.stops_2018_08 USING btree (train_run_id);


--
-- Name: stops_2018_09_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_09_sched_hour_utc_idx ON njt.stops_2018_09 USING btree (sched_hour_utc);


--
-- Name: stops_2018_09_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_09_to_station_id_scheduled_local_idx ON njt.stops_2018_09 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_09_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_09_train_run_id_idx ON njt.stops_2018_09 USING btree (train_run_id);


--
-- Name: stops_2018_10_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_10_sched_hour_utc_idx ON njt.stops_2018_10 USING btree (sched_hour_utc);


--
-- Name: stops_2018_10_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_10_to_station_id_scheduled_local_idx ON njt.stops_2018_10 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_10_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_10_train_run_id_idx ON njt.stops_2018_10 USING btree (train_run_id);


--
-- Name: stops_2018_11_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_11_sched_hour_utc_idx ON njt.stops_2018_11 USING btree (sched_hour_utc);


--
-- Name: stops_2018_11_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_11_to_station_id_scheduled_local_idx ON njt.stops_2018_11 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_11_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_11_train_run_id_idx ON njt.stops_2018_11 USING btree (train_run_id);


--
-- Name: stops_2018_12_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_12_sched_hour_utc_idx ON njt.stops_2018_12 USING btree (sched_hour_utc);


--
-- Name: stops_2018_12_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_12_to_station_id_scheduled_local_idx ON njt.stops_2018_12 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2018_12_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2018_12_train_run_id_idx ON njt.stops_2018_12 USING btree (train_run_id);


--
-- Name: stops_2019_01_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_01_sched_hour_utc_idx ON njt.stops_2019_01 USING btree (sched_hour_utc);


--
-- Name: stops_2019_01_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_01_to_station_id_scheduled_local_idx ON njt.stops_2019_01 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_01_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_01_train_run_id_idx ON njt.stops_2019_01 USING btree (train_run_id);


--
-- Name: stops_2019_02_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_02_sched_hour_utc_idx ON njt.stops_2019_02 USING btree (sched_hour_utc);


--
-- Name: stops_2019_02_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_02_to_station_id_scheduled_local_idx ON njt.stops_2019_02 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_02_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_02_train_run_id_idx ON njt.stops_2019_02 USING btree (train_run_id);


--
-- Name: stops_2019_03_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_03_sched_hour_utc_idx ON njt.stops_2019_03 USING btree (sched_hour_utc);


--
-- Name: stops_2019_03_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_03_to_station_id_scheduled_local_idx ON njt.stops_2019_03 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_03_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_03_train_run_id_idx ON njt.stops_2019_03 USING btree (train_run_id);


--
-- Name: stops_2019_04_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_04_sched_hour_utc_idx ON njt.stops_2019_04 USING btree (sched_hour_utc);


--
-- Name: stops_2019_04_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_04_to_station_id_scheduled_local_idx ON njt.stops_2019_04 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_04_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_04_train_run_id_idx ON njt.stops_2019_04 USING btree (train_run_id);


--
-- Name: stops_2019_05_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_05_sched_hour_utc_idx ON njt.stops_2019_05 USING btree (sched_hour_utc);


--
-- Name: stops_2019_05_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_05_to_station_id_scheduled_local_idx ON njt.stops_2019_05 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_05_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_05_train_run_id_idx ON njt.stops_2019_05 USING btree (train_run_id);


--
-- Name: stops_2019_06_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_06_sched_hour_utc_idx ON njt.stops_2019_06 USING btree (sched_hour_utc);


--
-- Name: stops_2019_06_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_06_to_station_id_scheduled_local_idx ON njt.stops_2019_06 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_06_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_06_train_run_id_idx ON njt.stops_2019_06 USING btree (train_run_id);


--
-- Name: stops_2019_07_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_07_sched_hour_utc_idx ON njt.stops_2019_07 USING btree (sched_hour_utc);


--
-- Name: stops_2019_07_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_07_to_station_id_scheduled_local_idx ON njt.stops_2019_07 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_07_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_07_train_run_id_idx ON njt.stops_2019_07 USING btree (train_run_id);


--
-- Name: stops_2019_08_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_08_sched_hour_utc_idx ON njt.stops_2019_08 USING btree (sched_hour_utc);


--
-- Name: stops_2019_08_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_08_to_station_id_scheduled_local_idx ON njt.stops_2019_08 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_08_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_08_train_run_id_idx ON njt.stops_2019_08 USING btree (train_run_id);


--
-- Name: stops_2019_09_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_09_sched_hour_utc_idx ON njt.stops_2019_09 USING btree (sched_hour_utc);


--
-- Name: stops_2019_09_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_09_to_station_id_scheduled_local_idx ON njt.stops_2019_09 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_09_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_09_train_run_id_idx ON njt.stops_2019_09 USING btree (train_run_id);


--
-- Name: stops_2019_10_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_10_sched_hour_utc_idx ON njt.stops_2019_10 USING btree (sched_hour_utc);


--
-- Name: stops_2019_10_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_10_to_station_id_scheduled_local_idx ON njt.stops_2019_10 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_10_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_10_train_run_id_idx ON njt.stops_2019_10 USING btree (train_run_id);


--
-- Name: stops_2019_11_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_11_sched_hour_utc_idx ON njt.stops_2019_11 USING btree (sched_hour_utc);


--
-- Name: stops_2019_11_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_11_to_station_id_scheduled_local_idx ON njt.stops_2019_11 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_11_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_11_train_run_id_idx ON njt.stops_2019_11 USING btree (train_run_id);


--
-- Name: stops_2019_12_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_12_sched_hour_utc_idx ON njt.stops_2019_12 USING btree (sched_hour_utc);


--
-- Name: stops_2019_12_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_12_to_station_id_scheduled_local_idx ON njt.stops_2019_12 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2019_12_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2019_12_train_run_id_idx ON njt.stops_2019_12 USING btree (train_run_id);


--
-- Name: stops_2020_01_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_01_sched_hour_utc_idx ON njt.stops_2020_01 USING btree (sched_hour_utc);


--
-- Name: stops_2020_01_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_01_to_station_id_scheduled_local_idx ON njt.stops_2020_01 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2020_01_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_01_train_run_id_idx ON njt.stops_2020_01 USING btree (train_run_id);


--
-- Name: stops_2020_02_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_02_sched_hour_utc_idx ON njt.stops_2020_02 USING btree (sched_hour_utc);


--
-- Name: stops_2020_02_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_02_to_station_id_scheduled_local_idx ON njt.stops_2020_02 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2020_02_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_02_train_run_id_idx ON njt.stops_2020_02 USING btree (train_run_id);


--
-- Name: stops_2020_03_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_03_sched_hour_utc_idx ON njt.stops_2020_03 USING btree (sched_hour_utc);


--
-- Name: stops_2020_03_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_03_to_station_id_scheduled_local_idx ON njt.stops_2020_03 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2020_03_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_03_train_run_id_idx ON njt.stops_2020_03 USING btree (train_run_id);


--
-- Name: stops_2020_04_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_04_sched_hour_utc_idx ON njt.stops_2020_04 USING btree (sched_hour_utc);


--
-- Name: stops_2020_04_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_04_to_station_id_scheduled_local_idx ON njt.stops_2020_04 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2020_04_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_04_train_run_id_idx ON njt.stops_2020_04 USING btree (train_run_id);


--
-- Name: stops_2020_05_sched_hour_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_05_sched_hour_utc_idx ON njt.stops_2020_05 USING btree (sched_hour_utc);


--
-- Name: stops_2020_05_to_station_id_scheduled_local_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_05_to_station_id_scheduled_local_idx ON njt.stops_2020_05 USING btree (to_station_id, scheduled_local);


--
-- Name: stops_2020_05_train_run_id_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE INDEX stops_2020_05_train_run_id_idx ON njt.stops_2020_05 USING btree (train_run_id);


--
-- Name: weather_features_wx_station_code_obs_utc_idx; Type: INDEX; Schema: njt; Owner: -
--

CREATE UNIQUE INDEX weather_features_wx_station_code_obs_utc_idx ON njt.weather_features USING btree (wx_station_code, obs_utc);


--
-- Name: stops_2018_03_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_03_pkey;


--
-- Name: stops_2018_03_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_03_sched_hour_utc_idx;


--
-- Name: stops_2018_03_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_03_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_03_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_03_train_run_id_idx;


--
-- Name: stops_2018_04_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_04_pkey;


--
-- Name: stops_2018_04_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_04_sched_hour_utc_idx;


--
-- Name: stops_2018_04_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_04_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_04_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_04_train_run_id_idx;


--
-- Name: stops_2018_05_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_05_pkey;


--
-- Name: stops_2018_05_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_05_sched_hour_utc_idx;


--
-- Name: stops_2018_05_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_05_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_05_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_05_train_run_id_idx;


--
-- Name: stops_2018_06_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_06_pkey;


--
-- Name: stops_2018_06_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_06_sched_hour_utc_idx;


--
-- Name: stops_2018_06_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_06_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_06_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_06_train_run_id_idx;


--
-- Name: stops_2018_07_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_07_pkey;


--
-- Name: stops_2018_07_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_07_sched_hour_utc_idx;


--
-- Name: stops_2018_07_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_07_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_07_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_07_train_run_id_idx;


--
-- Name: stops_2018_08_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_08_pkey;


--
-- Name: stops_2018_08_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_08_sched_hour_utc_idx;


--
-- Name: stops_2018_08_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_08_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_08_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_08_train_run_id_idx;


--
-- Name: stops_2018_09_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_09_pkey;


--
-- Name: stops_2018_09_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_09_sched_hour_utc_idx;


--
-- Name: stops_2018_09_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_09_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_09_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_09_train_run_id_idx;


--
-- Name: stops_2018_10_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_10_pkey;


--
-- Name: stops_2018_10_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_10_sched_hour_utc_idx;


--
-- Name: stops_2018_10_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_10_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_10_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_10_train_run_id_idx;


--
-- Name: stops_2018_11_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_11_pkey;


--
-- Name: stops_2018_11_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_11_sched_hour_utc_idx;


--
-- Name: stops_2018_11_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_11_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_11_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_11_train_run_id_idx;


--
-- Name: stops_2018_12_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2018_12_pkey;


--
-- Name: stops_2018_12_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2018_12_sched_hour_utc_idx;


--
-- Name: stops_2018_12_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2018_12_to_station_id_scheduled_local_idx;


--
-- Name: stops_2018_12_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2018_12_train_run_id_idx;


--
-- Name: stops_2019_01_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_01_pkey;


--
-- Name: stops_2019_01_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_01_sched_hour_utc_idx;


--
-- Name: stops_2019_01_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_01_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_01_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_01_train_run_id_idx;


--
-- Name: stops_2019_02_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_02_pkey;


--
-- Name: stops_2019_02_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_02_sched_hour_utc_idx;


--
-- Name: stops_2019_02_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_02_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_02_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_02_train_run_id_idx;


--
-- Name: stops_2019_03_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_03_pkey;


--
-- Name: stops_2019_03_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_03_sched_hour_utc_idx;


--
-- Name: stops_2019_03_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_03_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_03_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_03_train_run_id_idx;


--
-- Name: stops_2019_04_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_04_pkey;


--
-- Name: stops_2019_04_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_04_sched_hour_utc_idx;


--
-- Name: stops_2019_04_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_04_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_04_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_04_train_run_id_idx;


--
-- Name: stops_2019_05_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_05_pkey;


--
-- Name: stops_2019_05_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_05_sched_hour_utc_idx;


--
-- Name: stops_2019_05_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_05_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_05_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_05_train_run_id_idx;


--
-- Name: stops_2019_06_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_06_pkey;


--
-- Name: stops_2019_06_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_06_sched_hour_utc_idx;


--
-- Name: stops_2019_06_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_06_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_06_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_06_train_run_id_idx;


--
-- Name: stops_2019_07_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_07_pkey;


--
-- Name: stops_2019_07_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_07_sched_hour_utc_idx;


--
-- Name: stops_2019_07_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_07_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_07_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_07_train_run_id_idx;


--
-- Name: stops_2019_08_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_08_pkey;


--
-- Name: stops_2019_08_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_08_sched_hour_utc_idx;


--
-- Name: stops_2019_08_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_08_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_08_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_08_train_run_id_idx;


--
-- Name: stops_2019_09_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_09_pkey;


--
-- Name: stops_2019_09_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_09_sched_hour_utc_idx;


--
-- Name: stops_2019_09_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_09_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_09_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_09_train_run_id_idx;


--
-- Name: stops_2019_10_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_10_pkey;


--
-- Name: stops_2019_10_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_10_sched_hour_utc_idx;


--
-- Name: stops_2019_10_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_10_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_10_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_10_train_run_id_idx;


--
-- Name: stops_2019_11_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_11_pkey;


--
-- Name: stops_2019_11_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_11_sched_hour_utc_idx;


--
-- Name: stops_2019_11_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_11_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_11_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_11_train_run_id_idx;


--
-- Name: stops_2019_12_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2019_12_pkey;


--
-- Name: stops_2019_12_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2019_12_sched_hour_utc_idx;


--
-- Name: stops_2019_12_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2019_12_to_station_id_scheduled_local_idx;


--
-- Name: stops_2019_12_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2019_12_train_run_id_idx;


--
-- Name: stops_2020_01_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2020_01_pkey;


--
-- Name: stops_2020_01_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2020_01_sched_hour_utc_idx;


--
-- Name: stops_2020_01_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2020_01_to_station_id_scheduled_local_idx;


--
-- Name: stops_2020_01_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2020_01_train_run_id_idx;


--
-- Name: stops_2020_02_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2020_02_pkey;


--
-- Name: stops_2020_02_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2020_02_sched_hour_utc_idx;


--
-- Name: stops_2020_02_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2020_02_to_station_id_scheduled_local_idx;


--
-- Name: stops_2020_02_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2020_02_train_run_id_idx;


--
-- Name: stops_2020_03_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2020_03_pkey;


--
-- Name: stops_2020_03_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2020_03_sched_hour_utc_idx;


--
-- Name: stops_2020_03_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2020_03_to_station_id_scheduled_local_idx;


--
-- Name: stops_2020_03_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2020_03_train_run_id_idx;


--
-- Name: stops_2020_04_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2020_04_pkey;


--
-- Name: stops_2020_04_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2020_04_sched_hour_utc_idx;


--
-- Name: stops_2020_04_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2020_04_to_station_id_scheduled_local_idx;


--
-- Name: stops_2020_04_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2020_04_train_run_id_idx;


--
-- Name: stops_2020_05_pkey; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.stops_pkey ATTACH PARTITION njt.stops_2020_05_pkey;


--
-- Name: stops_2020_05_sched_hour_utc_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_sched_hour ATTACH PARTITION njt.stops_2020_05_sched_hour_utc_idx;


--
-- Name: stops_2020_05_to_station_id_scheduled_local_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_station_time ATTACH PARTITION njt.stops_2020_05_to_station_id_scheduled_local_idx;


--
-- Name: stops_2020_05_train_run_id_idx; Type: INDEX ATTACH; Schema: njt; Owner: -
--

ALTER INDEX njt.ix_stops_train ATTACH PARTITION njt.stops_2020_05_train_run_id_idx;


--
-- Name: event_windows event_windows_event_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.event_windows
    ADD CONSTRAINT event_windows_event_id_fkey FOREIGN KEY (event_id) REFERENCES njt.events(event_id) ON DELETE CASCADE;


--
-- Name: event_windows event_windows_station_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.event_windows
    ADD CONSTRAINT event_windows_station_id_fkey FOREIGN KEY (station_id) REFERENCES njt.stations(station_id);


--
-- Name: events events_venue_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.events
    ADD CONSTRAINT events_venue_id_fkey FOREIGN KEY (venue_id) REFERENCES njt.venues(venue_id);


--
-- Name: station_aliases station_aliases_station_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.station_aliases
    ADD CONSTRAINT station_aliases_station_id_fkey FOREIGN KEY (station_id) REFERENCES njt.stations(station_id);


--
-- Name: stations stations_wx_station_code_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.stations
    ADD CONSTRAINT stations_wx_station_code_fkey FOREIGN KEY (wx_station_code) REFERENCES njt.weather_stations(wx_station_code);


--
-- Name: stops stops_from_station_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE njt.stops
    ADD CONSTRAINT stops_from_station_id_fkey FOREIGN KEY (from_station_id) REFERENCES njt.stations(station_id);


--
-- Name: stops stops_to_station_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE njt.stops
    ADD CONSTRAINT stops_to_station_id_fkey FOREIGN KEY (to_station_id) REFERENCES njt.stations(station_id);


--
-- Name: stops stops_train_run_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE njt.stops
    ADD CONSTRAINT stops_train_run_id_fkey FOREIGN KEY (train_run_id) REFERENCES njt.trains(train_run_id);


--
-- Name: trains trains_dest_station_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.trains
    ADD CONSTRAINT trains_dest_station_id_fkey FOREIGN KEY (dest_station_id) REFERENCES njt.stations(station_id);


--
-- Name: trains trains_line_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.trains
    ADD CONSTRAINT trains_line_id_fkey FOREIGN KEY (line_id) REFERENCES njt.lines(line_id);


--
-- Name: trains trains_origin_station_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.trains
    ADD CONSTRAINT trains_origin_station_id_fkey FOREIGN KEY (origin_station_id) REFERENCES njt.stations(station_id);


--
-- Name: venue_aliases venue_aliases_venue_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.venue_aliases
    ADD CONSTRAINT venue_aliases_venue_id_fkey FOREIGN KEY (venue_id) REFERENCES njt.venues(venue_id);


--
-- Name: venue_station_map venue_station_map_station_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.venue_station_map
    ADD CONSTRAINT venue_station_map_station_id_fkey FOREIGN KEY (station_id) REFERENCES njt.stations(station_id);


--
-- Name: venue_station_map venue_station_map_venue_id_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.venue_station_map
    ADD CONSTRAINT venue_station_map_venue_id_fkey FOREIGN KEY (venue_id) REFERENCES njt.venues(venue_id);


--
-- Name: weather_hourly weather_hourly_wx_station_code_fkey; Type: FK CONSTRAINT; Schema: njt; Owner: -
--

ALTER TABLE ONLY njt.weather_hourly
    ADD CONSTRAINT weather_hourly_wx_station_code_fkey FOREIGN KEY (wx_station_code) REFERENCES njt.weather_stations(wx_station_code);


--
-- PostgreSQL database dump complete
--

\unrestrict nwaodn7FgfuTkKrlYvSpxp687plHMAip0tSS7ElPQbtkQi9r5kZ3lFw11NNth8v

