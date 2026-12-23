-- ============================================================================
-- AI Trade Bot - Supabase (PostgreSQL) DB 스키마
-- 기능:
--   1) 4단계 회원 등급 (FREE / LITE / PRO / VIP)
--   2) 1계정 1로그인 단일 세션 (HWID + session_token)
--   3) 정기결제(빌링키) · 무통장 기간 연장 결제 이력
--   4) 3종 피드백 (review: 후기 / bug: 버그 찾기 / feature: 추가 기능 요청)
--   5) Row Level Security (RLS) 보안 정책 (회원이 본인 등급 직접 변조 불가)
-- ============================================================================

create extension if not exists "pgcrypto";

-- ----------------------------------------------------------------------------
-- 1. 회원 등급 마스터 테이블 (4단계)
-- ----------------------------------------------------------------------------
create table if not exists public.plan_tiers (
    tier_code              text primary key check (tier_code in ('FREE', 'LITE', 'PRO', 'VIP')),
    tier_name              text not null,
    monthly_krw            integer not null default 0,
    monthly_usdt           numeric, -- 차후 USDT 결제 연동 시 사용
    daily_entry_limit_usdt numeric, -- null=무제한, 0=실전 자동 진입 불가 (현물 매수금 + 선물 투입 증거금 통합 합계)
    max_devices            integer not null default 1,
    max_exchange_accounts  integer not null default 1,
    max_positions          integer not null default 0, -- 0=별도 종목 수 제한 없음
    allow_auto_trade       boolean not null default false,
    allow_ai_exit          boolean not null default true,
    allow_whale_tab        boolean not null default true,
    description            text not null default '',
    sort_order             integer not null default 0
);

insert into public.plan_tiers (
    tier_code, tier_name, monthly_krw, daily_entry_limit_usdt,
    max_devices, max_exchange_accounts, max_positions,
    allow_auto_trade, allow_ai_exit, allow_whale_tab, description, sort_order
) values
    ('FREE', '프리 (무료)',      0,    0, 1, 1, 0, false, true, true, '전 기능 체험 (모의투자 무제한) · 실전 수동 주문 보조', 1),
    ('LITE', '라이트',       39000,  500, 1, 1, 0, true,  true, true, '전 기능 오픈 · 1일 자동 진입 한도 500 USDT · 1PC / 1계좌', 2),
    ('PRO',  '프로',         89000, 3000, 1, 1, 0, true,  true, true, '전 기능 오픈 · 1일 자동 진입 한도 3,000 USDT · 1PC / 1계좌', 3),
    ('VIP',  'VIP',         179000, null, 3, 3, 0, true,  true, true, '전 기능 · 1일 한도 무제한 · 동시 3PC / 3계좌 · 우선 지원', 4)
on conflict (tier_code) do update set
    tier_name              = excluded.tier_name,
    monthly_krw            = excluded.monthly_krw,
    daily_entry_limit_usdt = excluded.daily_entry_limit_usdt,
    max_devices            = excluded.max_devices,
    max_exchange_accounts  = excluded.max_exchange_accounts,
    max_positions          = excluded.max_positions,
    allow_auto_trade       = excluded.allow_auto_trade,
    allow_ai_exit          = excluded.allow_ai_exit,
    allow_whale_tab        = excluded.allow_whale_tab,
    description            = excluded.description,
    sort_order             = excluded.sort_order;

-- ----------------------------------------------------------------------------
-- 2. 회원 프로필 & 1계정 1로그인 단일 세션 + 1일 자동 진입 한도
-- ----------------------------------------------------------------------------
create table if not exists public.profiles (
    id                     uuid primary key references auth.users(id) on delete cascade,
    email                  text unique,
    nickname               text,
    tier                   text not null default 'FREE' references public.plan_tiers(tier_code),
    tier_expires_at        timestamptz,
    cycle_anchor_at        timestamptz, -- 구독 후 최초 실전 자동 진입 시각 (24시간 주기 기준점)
    current_window_start   timestamptz, -- 현재 24시간 구간 시작 시각
    daily_used_margin_usdt numeric not null default 0, -- 현재 구간 내 누적 투입 원금(현물+선물, 이월 없음)
    active_session_token   text,
    active_hwid            text,
    active_device_name     text,
    last_seen_at           timestamptz,
    role                   text not null default 'user' check (role in ('user', 'admin')),
    is_banned              boolean not null default false,
    created_at             timestamptz not null default now(),
    updated_at             timestamptz not null default now()
);

-- 신규 회원가입 시 profiles 자동 생성 트리거
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.profiles (id, email, nickname, tier)
    values (
        new.id,
        new.email,
        coalesce(new.raw_user_meta_data ->> 'nickname', split_part(new.email, '@', 1)),
        'FREE'
    )
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

-- ----------------------------------------------------------------------------
-- 3. 1계정 1로그인 RPC 함수 (앱 실행/로그인 시 호출)
-- ----------------------------------------------------------------------------
-- 로그인 시 새 세션 토큰을 발급하여 기존 PC 세션을 즉시 무효화
create or replace function public.claim_single_session(
    p_hwid        text,
    p_device_name text default 'Windows PC'
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_uid       uuid := auth.uid();
    v_prof      public.profiles%rowtype;
    v_new_token text;
    v_eff_tier  text;
begin
    if v_uid is null then
        raise exception 'AUTH_REQUIRED';
    end if;

    select * into v_prof from public.profiles where id = v_uid for update;
    if not found then
        raise exception 'PROFILE_NOT_FOUND';
    end if;
    if v_prof.is_banned then
        raise exception 'ACCOUNT_BANNED';
    end if;

    v_new_token := replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '');

    update public.profiles
    set active_session_token = v_new_token,
        active_hwid          = p_hwid,
        active_device_name   = left(coalesce(p_device_name, 'Windows PC'), 80),
        last_seen_at         = now(),
        updated_at           = now()
    where id = v_uid;

    if v_prof.tier <> 'FREE' and v_prof.tier_expires_at is not null and v_prof.tier_expires_at < now() then
        v_eff_tier := 'FREE';
    else
        v_eff_tier := v_prof.tier;
    end if;

    return jsonb_build_object(
        'ok', true,
        'session_token', v_new_token,
        'tier', v_eff_tier,
        'tier_expires_at', v_prof.tier_expires_at,
        'nickname', v_prof.nickname,
        'kicked_previous', (v_prof.active_hwid is not null and v_prof.active_hwid <> p_hwid)
    );
end;
$$;

-- 주기적 하트비트/세션 검증 (다른 PC에서 로그인했으면 valid=false 반환)
create or replace function public.verify_single_session(
    p_session_token text,
    p_hwid          text
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_uid      uuid := auth.uid();
    v_prof     public.profiles%rowtype;
    v_eff_tier text;
begin
    if v_uid is null then
        return jsonb_build_object('valid', false, 'reason', 'AUTH_REQUIRED');
    end if;

    select * into v_prof from public.profiles where id = v_uid;
    if not found or v_prof.is_banned then
        return jsonb_build_object('valid', false, 'reason', 'ACCOUNT_UNAVAILABLE');
    end if;

    if v_prof.active_session_token is distinct from p_session_token
       or v_prof.active_hwid is distinct from p_hwid then
        return jsonb_build_object(
            'valid', false,
            'reason', 'LOGGED_IN_ELSEWHERE',
            'active_device_name', v_prof.active_device_name
        );
    end if;

    update public.profiles
    set last_seen_at = now()
    where id = v_uid;

    if v_prof.tier <> 'FREE' and v_prof.tier_expires_at is not null and v_prof.tier_expires_at < now() then
        v_eff_tier := 'FREE';
    else
        v_eff_tier := v_prof.tier;
    end if;

    return jsonb_build_object(
        'valid', true,
        'tier', v_eff_tier,
        'tier_expires_at', v_prof.tier_expires_at,
        'nickname', v_prof.nickname
    );
end;
$$;

-- ----------------------------------------------------------------------------
-- 4. 구독(정기결제 빌링키 메타데이터) 및 결제 이력
--    ※ 카드 원본 번호는 절대 저장하지 않고 PG사 빌링키 토큰만 저장
-- ----------------------------------------------------------------------------
create table if not exists public.subscriptions (
    id                uuid primary key default gen_random_uuid(),
    user_id           uuid not null references public.profiles(id) on delete cascade,
    tier              text not null references public.plan_tiers(tier_code),
    provider          text not null check (provider in ('toss', 'portone', 'bank_manual')),
    billing_key_ref   text, -- 암호화/토큰화된 PG 빌링키 참조값
    status            text not null default 'active' check (status in ('active', 'paused', 'canceled', 'past_due')),
    current_period_end timestamptz,
    next_billing_at   timestamptz,
    pending_tier      text check (pending_tier in ('LITE', 'PRO', 'VIP')),
    created_at        timestamptz not null default now(),
    updated_at        timestamptz not null default now()
);

create table if not exists public.payments (
    id            uuid primary key default gen_random_uuid(),
    user_id       uuid not null references public.profiles(id) on delete cascade,
    order_id      text unique not null,
    tier          text not null references public.plan_tiers(tier_code),
    provider      text not null check (provider in ('toss', 'portone', 'bank_manual')),
    amount_krw    integer not null check (amount_krw >= 0),
    status        text not null check (status in ('pending', 'paid', 'failed', 'refunded')),
    period_days   integer not null default 30,
    paid_at       timestamptz,
    raw_memo      text,
    created_at    timestamptz not null default now()
);

-- ----------------------------------------------------------------------------
-- 5. 피드백 (3종: 후기 / 버그 찾기 / 추가 기능 요청)
-- ----------------------------------------------------------------------------
create table if not exists public.feedback (
    id            uuid primary key default gen_random_uuid(),
    user_id       uuid references public.profiles(id) on delete set null,
    category      text not null check (category in ('review', 'bug', 'feature')),
    rating        integer check (rating between 1 and 5),
    title         text not null,
    content       text not null,
    app_version   text,
    masked_log    text, -- API 키 마스킹 후 선택 첨부된 최근 로그
    is_public     boolean not null default false, -- 관리자 승인 후 홈페이지 후기 노출
    status        text not null default 'new' check (status in ('new', 'in_review', 'planned', 'done', 'rejected')),
    admin_reply   text,
    created_at    timestamptz not null default now(),
    updated_at    timestamptz not null default now()
);

create index if not exists idx_feedback_cat_pub on public.feedback (category, is_public, created_at desc);
create index if not exists idx_payments_user on public.payments (user_id, created_at desc);

-- ----------------------------------------------------------------------------
-- 6. Row Level Security (RLS) 정책
-- ----------------------------------------------------------------------------
alter table public.plan_tiers    enable row level security;
alter table public.profiles      enable row level security;
alter table public.subscriptions enable row level security;
alter table public.payments      enable row level security;
alter table public.feedback      enable row level security;

-- 등급 안내: 누구나 조회 가능
drop policy if exists "plan_tiers_public_read" on public.plan_tiers;
create policy "plan_tiers_public_read"
    on public.plan_tiers for select using (true);

-- 프로필: 본인 정보만 조회 가능 (등급/만료일 직접 수정은 차단, 닉네임 수정만 허용하거나 RPC 사용)
drop policy if exists "profiles_self_read" on public.profiles;
create policy "profiles_self_read"
    on public.profiles for select using (auth.uid() = id);

-- 구독·결제 이력: 본인 내역만 조회 가능 (생성은 서버/웹훅 service_role 전용)
drop policy if exists "subscriptions_self_read" on public.subscriptions;
create policy "subscriptions_self_read"
    on public.subscriptions for select using (auth.uid() = user_id);

drop policy if exists "payments_self_read" on public.payments;
create policy "payments_self_read"
    on public.payments for select using (auth.uid() = user_id);

-- 피드백: 로그인 유저는 작성 및 본인 글 조회 가능, 공개 승인된 후기(review + is_public)는 누구나 조회 가능
drop policy if exists "feedback_insert_auth" on public.feedback;
create policy "feedback_insert_auth"
    on public.feedback for insert with check (auth.uid() = user_id);

drop policy if exists "feedback_read_own_or_public_review" on public.feedback;
create policy "feedback_read_own_or_public_review"
    on public.feedback for select using (
        auth.uid() = user_id
        or (category = 'review' and is_public = true)
    );

-- ----------------------------------------------------------------------------
-- 7. 회원 탈퇴 RPC 함수 (본인 계정 영구 삭제)
--    ※ auth.users 삭제 시 profiles/subscriptions/payments는 CASCADE 삭제되고,
--      feedback.user_id는 SET NULL로 익명 처리됩니다.
-- ----------------------------------------------------------------------------
create or replace function public.delete_my_account()
returns jsonb
language plpgsql
security definer
set search_path = public, auth
as $$
declare
    v_uid uuid := auth.uid();
begin
    if v_uid is null then
        raise exception 'AUTH_REQUIRED';
    end if;

    delete from auth.users where id = v_uid;
    return jsonb_build_object('ok', true);
end;
$$;

revoke all on function public.delete_my_account() from public;
revoke all on function public.delete_my_account() from anon;
grant execute on function public.delete_my_account() to authenticated;

-- ----------------------------------------------------------------------------
-- 8. 1일 실전 자동 진입 한도 RPC (첫 진입 시각 기준 24시간 고정 · 이월 없음)
--    ※ 현물 자동 매수금 + 선물 자동 투입 증거금 통합 합계만 차감
--    ※ 모의투자(Demo) · 수동 주문 · 청산(TP/SL/부분 청산)은 호출하지 않음
-- ----------------------------------------------------------------------------
create or replace function public.check_and_refresh_daily_quota()
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_uid          uuid := auth.uid();
    v_prof         public.profiles%rowtype;
    v_tier_row     public.plan_tiers%rowtype;
    v_eff_tier     text;
    v_cycles       bigint;
    v_win_start    timestamptz;
    v_used         numeric;
    v_remaining    numeric;
    v_next_reset   timestamptz;
begin
    if v_uid is null then
        raise exception 'AUTH_REQUIRED';
    end if;

    select * into v_prof from public.profiles where id = v_uid for update;
    if not found or v_prof.is_banned then
        raise exception 'ACCOUNT_UNAVAILABLE';
    end if;

    if v_prof.tier <> 'FREE' and v_prof.tier_expires_at is not null and v_prof.tier_expires_at < now() then
        v_eff_tier := 'FREE';
    else
        v_eff_tier := v_prof.tier;
    end if;

    select * into v_tier_row from public.plan_tiers where tier_code = v_eff_tier;

    v_used := coalesce(v_prof.daily_used_margin_usdt, 0);
    v_win_start := v_prof.current_window_start;

    if v_prof.cycle_anchor_at is not null then
        v_cycles := floor(extract(epoch from (now() - v_prof.cycle_anchor_at)) / 86400.0)::bigint;
        if v_cycles < 0 then v_cycles := 0; end if;
        v_win_start := v_prof.cycle_anchor_at + (v_cycles * interval '24 hours');
        if v_prof.current_window_start is null or v_win_start > v_prof.current_window_start then
            v_used := 0;
            update public.profiles
            set current_window_start   = v_win_start,
                daily_used_margin_usdt = 0,
                updated_at             = now()
            where id = v_uid;
        else
            v_win_start := v_prof.current_window_start;
        end if;
        v_next_reset := v_win_start + interval '24 hours';
    end if;

    if v_tier_row.daily_entry_limit_usdt is null then
        v_remaining := null; -- 무제한
    else
        v_remaining := greatest(0, v_tier_row.daily_entry_limit_usdt - v_used);
    end if;

    return jsonb_build_object(
        'ok', true,
        'tier', v_eff_tier,
        'allow_auto_trade', v_tier_row.allow_auto_trade,
        'daily_limit_usdt', v_tier_row.daily_entry_limit_usdt,
        'used_usdt', v_used,
        'remaining_usdt', v_remaining,
        'cycle_anchor_at', v_prof.cycle_anchor_at,
        'window_start_at', v_win_start,
        'next_reset_at', v_next_reset
    );
end;
$$;

create or replace function public.record_live_auto_entry(
    p_margin_usdt numeric
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_uid          uuid := auth.uid();
    v_prof         public.profiles%rowtype;
    v_tier_row     public.plan_tiers%rowtype;
    v_eff_tier     text;
    v_now          timestamptz := now();
    v_anchor       timestamptz;
    v_win_start    timestamptz;
    v_cycles       bigint;
    v_used         numeric;
    v_new_used     numeric;
    v_remaining    numeric;
begin
    if v_uid is null then
        raise exception 'AUTH_REQUIRED';
    end if;
    if p_margin_usdt is null or p_margin_usdt <= 0 then
        return jsonb_build_object('allowed', false, 'reason', 'INVALID_AMOUNT');
    end if;

    select * into v_prof from public.profiles where id = v_uid for update;
    if not found or v_prof.is_banned then
        return jsonb_build_object('allowed', false, 'reason', 'ACCOUNT_UNAVAILABLE');
    end if;

    if v_prof.tier <> 'FREE' and v_prof.tier_expires_at is not null and v_prof.tier_expires_at < v_now then
        v_eff_tier := 'FREE';
    else
        v_eff_tier := v_prof.tier;
    end if;

    select * into v_tier_row from public.plan_tiers where tier_code = v_eff_tier;

    if not v_tier_row.allow_auto_trade or (v_tier_row.daily_entry_limit_usdt is not null and v_tier_row.daily_entry_limit_usdt <= 0) then
        return jsonb_build_object('allowed', false, 'reason', 'TIER_UPGRADE_REQUIRED', 'tier', v_eff_tier);
    end if;

    v_anchor := v_prof.cycle_anchor_at;
    v_win_start := v_prof.current_window_start;
    v_used := coalesce(v_prof.daily_used_margin_usdt, 0);

    if v_anchor is null then
        -- 구독 후 최초 실전 자동 진입 시각을 24시간 기준점으로 고정
        v_anchor := v_now;
        v_win_start := v_now;
        v_used := 0;
    else
        v_cycles := floor(extract(epoch from (v_now - v_anchor)) / 86400.0)::bigint;
        if v_cycles < 0 then v_cycles := 0; end if;
        v_win_start := v_anchor + (v_cycles * interval '24 hours');
        if v_prof.current_window_start is null or v_win_start > v_prof.current_window_start then
            -- 리셋 시각 경과: 남은 한도 이월 없이 0으로 초기화
            v_used := 0;
        else
            v_win_start := v_prof.current_window_start;
        end if;
    end if;

    v_new_used := v_used + p_margin_usdt;
    if v_tier_row.daily_entry_limit_usdt is not null and v_new_used > v_tier_row.daily_entry_limit_usdt then
        return jsonb_build_object(
            'allowed', false,
            'reason', 'DAILY_LIMIT_EXCEEDED',
            'tier', v_eff_tier,
            'daily_limit_usdt', v_tier_row.daily_entry_limit_usdt,
            'used_usdt', v_used,
            'remaining_usdt', greatest(0, v_tier_row.daily_entry_limit_usdt - v_used),
            'next_reset_at', v_win_start + interval '24 hours'
        );
    end if;

    update public.profiles
    set cycle_anchor_at        = v_anchor,
        current_window_start   = v_win_start,
        daily_used_margin_usdt = v_new_used,
        updated_at             = v_now
    where id = v_uid;

    if v_tier_row.daily_entry_limit_usdt is null then
        v_remaining := null;
    else
        v_remaining := greatest(0, v_tier_row.daily_entry_limit_usdt - v_new_used);
    end if;

    return jsonb_build_object(
        'allowed', true,
        'tier', v_eff_tier,
        'daily_limit_usdt', v_tier_row.daily_entry_limit_usdt,
        'used_usdt', v_new_used,
        'remaining_usdt', v_remaining,
        'cycle_anchor_at', v_anchor,
        'window_start_at', v_win_start,
        'next_reset_at', v_win_start + interval '24 hours'
    );
end;
$$;

revoke all on function public.check_and_refresh_daily_quota() from public;
revoke all on function public.check_and_refresh_daily_quota() from anon;
grant execute on function public.check_and_refresh_daily_quota() to authenticated;

revoke all on function public.record_live_auto_entry(numeric) from public;
revoke all on function public.record_live_auto_entry(numeric) from anon;
grant execute on function public.record_live_auto_entry(numeric) to authenticated;