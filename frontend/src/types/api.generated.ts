// Generated from docs/api/schemas/openapi.json by "npm run api-types". Do not edit.
export type paths = Record<string, never>;
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        AcceptedChange: {
            kind: components["schemas"]["AcceptedChangeKind"];
            /** @description The exercise of the plan */
            exercise_name: string;
            /** @description The accepted exercise; null for an advice */
            new_exercise_name: string | null;
        };
        /** @enum {string} */
        AcceptedChangeKind: "replacement" | "alternative" | "advice";
        /** @description Settings: the e-mail is read-only, so it is not a field (an unknown field is 422). */
        AccountUpdate: {
            /** @description 1–80 characters after trimming */
            display_name: string;
        };
        AgentAnswer: {
            /** @description What the coach asked to consider */
            wish: string | null;
            /** @description How the agent took the wish into account */
            wish_answer: string | null;
            /** @description Hints about the whole class; they change nothing in the plan */
            notes: string[];
        };
        AgentRunInfo: {
            id: number;
            /** @description running; done: the AI set is ready; timeout, step_limit, error: no new set; outdated: the class changed while the agent worked */
            status: components["schemas"]["AgentRunStatus"];
            wish: string | null;
            /** Format: date-time */
            started_at: string;
            finished_at: string | null;
            /** @description The tool calls so far, in order */
            steps: components["schemas"]["AgentStep"][];
        };
        /** @enum {string} */
        AgentRunStatus: "running" | "done" | "timeout" | "step_limit" | "error" | "outdated";
        AgentStart: {
            /** @description Optional: what the agent should consider today, in plain words. It is sent to the language model, so it must not name people or describe their health */
            wish?: string | null;
            /**
             * @description The coach agrees to lose the decisions on the present AI set
             * @default false
             */
            confirm_replace?: boolean;
        };
        AgentState: {
            /** @description false: no language model is configured, only the Rules set */
            is_available: boolean;
            /** @description The session has an AI set (also from an earlier run) */
            has_set: boolean;
            /** @description The latest run */
            run: components["schemas"]["AgentRunInfo"] | null;
        };
        AgentStep: {
            tool: string;
            /** @description The call was refused; the agent corrects it */
            is_error: boolean;
        };
        BodyAreaOut: {
            id: number;
            code: string;
            name: string;
            /** @description Number of joints in the area; the library filter by body area uses joints, so an area without joints (abdomen) finds no exercises */
            joint_count: number;
        };
        CheckinBodyArea: {
            id: number;
            code: string;
            name_en: string;
            name_ru: string;
        };
        /** @description What the live counter polls: only the number, never the answers. */
        CheckinCount: {
            count: number;
            status: components["schemas"]["SessionStatus"];
        };
        /** @description One anonymous answer. Repeated answers are prevented only in the browser (localStorage). */
        CheckinCreate: {
            energy: components["schemas"]["Energy"];
            poor_sleep: boolean;
            /**
             * @description Ids of the body areas with discomfort; empty = none
             * @default []
             */
            discomfort?: number[];
            /** @description Language the form was filled in */
            language: components["schemas"]["FormLanguage"];
        };
        /** @enum {string} */
        CheckinFactor: "discomfort" | "low_energy" | "poor_sleep";
        /**
         * @description What the participant's form shows: the coach and the start of the class.
         *     No group name, no session id, no counts.
         */
        CheckinForm: {
            status: components["schemas"]["CheckinFormStatus"];
            /** @description Display name of the coach */
            coach_name: string;
            /** Format: date-time */
            starts_at: string;
            /** @description The body parts the form asks about, in body order */
            body_areas: components["schemas"]["CheckinBodyArea"][];
        };
        /** @enum {string} */
        CheckinFormStatus: "open" | "closed";
        /** @description Aggregated answers of one session (US3.4): counts only, never an individual check-in. */
        CheckinSummary: {
            session_id: number;
            status: components["schemas"]["SessionStatus"];
            checkin_count: number;
            participants_present: number | null;
            /** @description The number shares are counted from: participants present, or the number of check-ins when it is higher or the number present is not entered yet */
            base_count: number;
            /** @description More check-ins than participants present: the coach sees a warning */
            checkins_exceed_present: boolean;
            low_energy_count: number;
            poor_sleep_count: number;
            /** @description Every body part of the check-in form */
            discomfort: components["schemas"]["DiscomfortCount"][];
        };
        ClassExercise: {
            id: number;
            name: string;
            is_symmetric: boolean;
        };
        ClassFinish: {
            /** @description Only for a class without check-ins that is still open: how many people came (required then). A session after "Finish preparation" already has the number */
            participants_present?: number | null;
        };
        ClassItem: {
            plan_item_id: number;
            phase: components["schemas"]["Phase"];
            /** @description Order within the phase, from 1 */
            position: number;
            side: components["schemas"]["Side"];
            /** @description The exercise done: the candidate of an accepted replacement */
            exercise: components["schemas"]["ClassExercise"];
            reps_count: number;
            duration_sec: number;
            /** @description The exercise of the plan when an accepted replacement took its place (no mark in the UI) */
            replaced_exercise: components["schemas"]["ClassExercise"] | null;
            /** @description Accepted alternatives, shown next to this exercise */
            alternatives: components["schemas"]["ClassVersion"][];
            /** @description An accepted warning: fewer repetitions, a smaller amplitude, a slower pace */
            keep_in_mind: boolean;
        };
        /** @description An accepted alternative (BR9): shown next to the original, both for the whole group. */
        ClassVersion: {
            exercise: components["schemas"]["ClassExercise"];
            reps_count: number;
            duration_sec: number;
        };
        /** @description The logged-in coach. The e-mail is shown read-only in Settings. */
        CoachAccount: {
            id: number;
            email: string;
            display_name: string;
        };
        /** @enum {string} */
        Decision: "accepted" | "declined";
        DecisionCreate: {
            /** @description accepted ("Remind in class" for a warning) or declined ("Skip") */
            decision: components["schemas"]["Decision"];
        };
        DiscomfortCount: {
            body_area_id: number;
            code: string;
            name: string;
            count: number;
        };
        /** @enum {string} */
        Energy: "low" | "normal" | "high";
        ErrorBody: {
            /** @description Stable machine-readable code */
            code: string;
            /** @description Human-readable message */
            message: string;
            /** @description Only for validation_error */
            details?: components["schemas"]["ErrorDetail"][] | null;
            /** @description Also sent in the X-Request-ID header; quote it when reporting a problem */
            request_id?: string | null;
        };
        ErrorDetail: {
            location: string;
            message: string;
        };
        ErrorResponse: {
            error: components["schemas"]["ErrorBody"];
        };
        ExerciseDetail: {
            id: number;
            name: string;
            mode: components["schemas"]["ExerciseMode"];
            starting_pose: components["schemas"]["StartingPose"];
            difficulty: number;
            is_symmetric: boolean;
            rep_duration_sec: number;
            is_active: boolean;
            families: string[];
            description: string | null;
            joints: components["schemas"]["JointLoad"][];
            muscles: components["schemas"]["MuscleRef"][];
            compensations: components["schemas"]["ExerciseRef"][];
            variations: components["schemas"]["Variation"][];
            regressions: components["schemas"]["ExerciseRef"][];
            progressions: components["schemas"]["ExerciseRef"][];
        };
        /** @enum {string} */
        ExerciseMode: "dynamic" | "static" | "stato_dynamic";
        ExerciseRef: {
            id: number;
            name: string;
            difficulty: number;
        };
        /** @enum {string} */
        ExerciseSort: "name" | "difficulty";
        ExerciseSummary: {
            id: number;
            name: string;
            mode: components["schemas"]["ExerciseMode"];
            starting_pose: components["schemas"]["StartingPose"];
            difficulty: number;
            is_symmetric: boolean;
            rep_duration_sec: number;
            is_active: boolean;
            families: string[];
        };
        /** @enum {string} */
        ExplanationSource: "template" | "llm";
        FactorCount: {
            factor: components["schemas"]["CheckinFactor"];
            /** @description Only for discomfort */
            body_area_id: number | null;
            /** @description Only for discomfort, e.g. Knee */
            body_area_name: string | null;
            /** @description Participants who reported it */
            count: number;
        };
        FamilyOut: {
            id: number;
            name: string;
            /** @description Number of active exercises in the family */
            exercise_count: number;
            /** @description Names of the first active exercises of the family, alphabetical (at most 3) */
            first_exercises: string[];
        };
        /** @enum {string} */
        FormLanguage: "en" | "ru";
        GroupFactor: {
            factor: components["schemas"]["GroupFactorKind"];
            /** @description Only for discomfort */
            body_area_id: number | null;
            /** @description Name of the body part; only for discomfort */
            name: string | null;
            /** @description Recent classes in which at least one participant reported it */
            class_count: number;
        };
        /**
         * @description What participants report in the check-in (the factors of the recommendations).
         * @enum {string}
         */
        GroupFactorKind: "discomfort" | "low_energy" | "poor_sleep";
        GroupListItem: {
            /** @description As written in the latest session */
            group_name: string;
            /** @description Completed classes (status done) */
            class_count: number;
            /** @description Start of the latest completed class */
            last_class_at: string | null;
            /** @description Start of the next planned session */
            next_session_at: string | null;
        };
        /** @description One completed class: group counts and accepted recommendations, never a single answer. */
        GroupSession: {
            id: number;
            /** Format: date-time */
            starts_at: string;
            plan: components["schemas"]["GroupSessionPlan"];
            participants_present: number;
            checkin_count: number;
            /** @description Shares are counted from it, as in the check-in summary */
            base_count: number;
            low_energy_count: number;
            poor_sleep_count: number;
            /** @description Only body parts that were reported */
            discomfort: components["schemas"]["DiscomfortCount"][];
            /** @description In class order */
            accepted_changes: components["schemas"]["AcceptedChange"][];
        };
        GroupSessionPlan: {
            id: number;
            title: string;
        };
        /** @description Totals over the completed classes of a group and what its participants report repeatedly. */
        GroupSummary: {
            /** @description As written in the latest completed class */
            group_name: string;
            /** @description Completed classes (status done) */
            class_count: number;
            /** @description Participants per class; null without classes */
            average_present: number | null;
            /** @description Check-ins divided by participants, 0–1, from the sums over all completed classes (as KPI K2); null without classes */
            checkin_share: number | null;
            /** @description The classes `factors` are counted in: the latest completed ones with check-ins */
            recent_class_count: number;
            /** @description Most frequent first; only factors that were reported */
            factors: components["schemas"]["GroupFactor"][];
        };
        JointLoad: {
            joint: string;
            is_primary: boolean;
            load_level: components["schemas"]["LoadLevel"];
        };
        /** @enum {string} */
        LoadLevel: "low" | "medium" | "high";
        LoginRequest: {
            email: string;
            password: string;
        };
        MuscleRef: {
            muscle: string;
            is_primary: boolean;
        };
        Page_ExerciseSummary_: {
            items: components["schemas"]["ExerciseSummary"][];
            /** @description Number of items that match the filters (all pages) */
            total: number;
            /** @description Page size that was used */
            limit: number;
            /** @description Number of items skipped before this page */
            offset: number;
        };
        Page_GroupListItem_: {
            items: components["schemas"]["GroupListItem"][];
            /** @description Number of items that match the filters (all pages) */
            total: number;
            /** @description Page size that was used */
            limit: number;
            /** @description Number of items skipped before this page */
            offset: number;
        };
        Page_GroupSession_: {
            items: components["schemas"]["GroupSession"][];
            /** @description Number of items that match the filters (all pages) */
            total: number;
            /** @description Page size that was used */
            limit: number;
            /** @description Number of items skipped before this page */
            offset: number;
        };
        Page_PlanSummary_: {
            items: components["schemas"]["PlanSummary"][];
            /** @description Number of items that match the filters (all pages) */
            total: number;
            /** @description Page size that was used */
            limit: number;
            /** @description Number of items skipped before this page */
            offset: number;
        };
        Page_SessionSummary_: {
            items: components["schemas"]["SessionSummary"][];
            /** @description Number of items that match the filters (all pages) */
            total: number;
            /** @description Page size that was used */
            limit: number;
            /** @description Number of items skipped before this page */
            offset: number;
        };
        PasswordChange: {
            current_password: string;
            /** @description 10–256 characters, not only spaces */
            new_password: string;
        };
        /** @enum {string} */
        Phase: "warm_up" | "main" | "cool_down";
        PlanCheck: {
            plan_id: number;
            /** @description Version of the plan that was checked */
            version: string;
            /** @description Empty = "No issues found" (US2.2 AC3) */
            warnings: components["schemas"]["PlanWarning"][];
        };
        PlanCopyCreate: {
            /** @description Empty = the title plus " (copy)" */
            title?: string | null;
        };
        PlanCreate: {
            title: string;
            notes?: string | null;
            target_duration_min?: number | null;
        };
        PlanDetail: {
            id: number;
            title: string;
            status: components["schemas"]["PlanStatus"];
            display_status: components["schemas"]["PlanDisplayStatus"];
            /** @description True once the check-in of a session that uses the plan is closed; a locked plan never changes (duplicate it instead) */
            is_locked: boolean;
            /** @description Planned class length; empty only in a draft */
            target_duration_min: number | null;
            /** @description Calculated from the items, as in the BR8 check */
            duration_sec: number;
            /** @description Number of items (a left/right pair counts as two) */
            item_count: number;
            /** @description Sessions of the plan with the check-in closed */
            used_count: number;
            /** @description Start of the latest session in the past */
            last_used_at: string | null;
            /** Format: date-time */
            updated_at: string;
            notes: string | null;
            /** Format: date-time */
            created_at: string;
            /** @description Changes with every change of the plan or its items; also sent as the ETag header. Send it back in If-Match to make sure nothing changed meanwhile */
            version: string;
            /** @description In class order: warm-up, main, cool-down, then position */
            items: components["schemas"]["PlanItemOut"][];
        };
        /**
         * @description Status shown to the coach: draft and completed are both Draft; locked is calculated.
         * @enum {string}
         */
        PlanDisplayStatus: "draft" | "ready" | "locked";
        PlanExercise: {
            id: number;
            name: string;
            mode: components["schemas"]["ExerciseMode"];
            difficulty: number;
            is_symmetric: boolean;
            rep_duration_sec: number;
            is_active: boolean;
        };
        PlanFinish: {
            /**
             * @description "Finish anyway": the coach has seen the warnings and the plan becomes ready
             * @default false
             */
            confirm_warnings?: boolean;
        };
        PlanFinishResult: {
            plan: components["schemas"]["PlanDetail"];
            /** @description The result of the check that was run */
            warnings: components["schemas"]["PlanWarning"][];
        };
        PlanItemCreate: {
            exercise_id: number;
            phase: components["schemas"]["Phase"];
            /** @description Place in the phase, from 1; empty = at the end of the phase */
            position?: number | null;
            /**
             * @description `both` of an asymmetric exercise = alternating sides; `left` or `right` (asymmetric exercises only) also adds the other side right after it with the same reps
             * @default both
             */
            side?: components["schemas"]["Side"];
            /** @description Total repetitions of the item; even for an asymmetric exercise with side `both` (alternating sides). The item duration follows from it */
            reps_count: number;
        };
        PlanItemOut: {
            id: number;
            phase: components["schemas"]["Phase"];
            /** @description Order within the phase, from 1 */
            position: number;
            side: components["schemas"]["Side"];
            /** @description Total repetitions of the item; side `both` of an asymmetric exercise means alternating sides, so the number is even */
            reps_count: number;
            duration_sec: number;
            exercise: components["schemas"]["PlanExercise"];
        };
        /** @description Change reps or side, or move the item: `phase` and/or `position` (empty position = end). */
        PlanItemUpdate: {
            phase?: components["schemas"]["Phase"] | null;
            position?: number | null;
            side?: components["schemas"]["Side"] | null;
            reps_count?: number | null;
        };
        /** @enum {string} */
        PlanSort: "recently_used" | "last_edited" | "title" | "duration";
        /**
         * @description Status stored in the database.
         * @enum {string}
         */
        PlanStatus: "draft" | "completed" | "reviewed";
        PlanSummary: {
            id: number;
            title: string;
            status: components["schemas"]["PlanStatus"];
            display_status: components["schemas"]["PlanDisplayStatus"];
            /** @description True once the check-in of a session that uses the plan is closed; a locked plan never changes (duplicate it instead) */
            is_locked: boolean;
            /** @description Planned class length; empty only in a draft */
            target_duration_min: number | null;
            /** @description Calculated from the items, as in the BR8 check */
            duration_sec: number;
            /** @description Number of items (a left/right pair counts as two) */
            item_count: number;
            /** @description Sessions of the plan with the check-in closed */
            used_count: number;
            /** @description Start of the latest session in the past */
            last_used_at: string | null;
            /** Format: date-time */
            updated_at: string;
        };
        /** @description Only the fields sent are changed; `null` clears notes or the target duration. */
        PlanUpdate: {
            title?: string | null;
            notes?: string | null;
            target_duration_min?: number | null;
        };
        PlanWarning: {
            /** @description BR1–BR8; not shown in the UI (the message names the rule) */
            rule_id: number;
            /** @description What is wrong, in words, with the exercise names */
            message: string;
            /** @description Plan items the warning is about (empty for the whole plan) */
            item_ids: number[];
        };
        PreparationFinish: {
            /**
             * @description "Finish anyway": the coach has seen the new warnings of the session plan
             * @default false
             */
            confirm_warnings?: boolean;
            /**
             * @description The set the class uses; only its recommendations need decisions
             * @default rules
             */
            recommendation_set?: components["schemas"]["RecommendationSet"];
        };
        PreparationFinishResult: {
            /** @description reviewed when finished, still closed when not */
            session: components["schemas"]["SessionDetail"];
            /** @description New warnings of the concrete session plan (BR1–BR8) that the plan itself did not have; empty = nothing new */
            warnings: components["schemas"]["PlanWarning"][];
        };
        RecommendationCard: {
            id: number;
            /** @description 9 alternative, 10 replacement, 11 warning (no candidate found) */
            rule_id: number;
            form: components["schemas"]["RecommendationForm"];
            /** @description No suitable candidate: general advice only (BR11) */
            is_warning: boolean;
            place: components["schemas"]["RecommendedPlace"];
            candidate: components["schemas"]["RecommendedExercise"] | null;
            /** @description Repetitions of the candidate: those of the original, or changed to keep the class within its target ±5 min */
            candidate_reps_count: number | null;
            /** @description The same for the other side of a pair */
            pair_candidate_reps_count: number | null;
            /** @description The highest count of its factors */
            affected_count: number;
            /** @description Strongest first */
            factors: components["schemas"]["FactorCount"][];
            explanation: string;
            explanation_source: components["schemas"]["ExplanationSource"];
            /** @description null while the coach has not decided */
            decision: components["schemas"]["Decision"] | null;
            /** @description AI set only: the Rules set has the same exercise at this place */
            same_as_rules?: boolean | null;
            /** @description AI set only: what the Rules set suggests here, if it is different */
            rules_candidate?: components["schemas"]["RecommendedExercise"] | null;
        };
        /** @enum {string} */
        RecommendationForm: "alternative" | "replacement";
        /** @enum {string} */
        RecommendationSet: "rules" | "ai";
        RecommendedExercise: {
            id: number;
            name: string;
            /** @description false: with side both the sides alternate */
            is_symmetric: boolean;
        };
        /** @description The place in the plan: one item, or a left/right pair of one exercise in one phase. */
        RecommendedPlace: {
            plan_item_id: number;
            /** @description The other side of a left/right pair */
            pair_plan_item_id: number | null;
            phase: components["schemas"]["Phase"];
            /** @description Side of the first item: both, left or right */
            side: components["schemas"]["Side"];
            exercise: components["schemas"]["RecommendedExercise"];
            /** @description Repetitions of the first item in the plan */
            reps_count: number;
            pair_reps_count: number | null;
        };
        /**
         * @description The plan of the class with the coach's decisions (view v_session_plan). Any session status;
         *     before the check-in is closed it is the plan itself. No participant data (US5.2 AC1).
         */
        SessionClassPlan: {
            session_id: number;
            status: components["schemas"]["SessionStatus"];
            /** @description Sum of the items (alternatives not counted) */
            duration_sec: number;
            /** @description In class order: warm-up, main part, cool-down */
            items: components["schemas"]["ClassItem"][];
        };
        SessionClose: {
            /** @description Number of participants at the class when the check-in closes */
            participants_present: number;
        };
        SessionCreate: {
            /** @description A ready plan of the coach (status reviewed, also locked) */
            plan_id: number;
            /** @description Free text label of the group, e.g. Tuesday evening */
            group_name: string;
            /**
             * Format: date-time
             * @description Start of the class with a time zone offset, e.g. 2027-01-07T18:00:00+02:00
             */
            starts_at: string;
        };
        SessionDetail: {
            id: number;
            group_name: string;
            /** Format: date-time */
            starts_at: string;
            /**
             * Format: date-time
             * @description Planned end: start + calculated duration of the plan
             */
            ends_at: string;
            status: components["schemas"]["SessionStatus"];
            display_status: components["schemas"]["SessionDisplayStatus"];
            /** @description Number of check-ins received (only the count) */
            checkin_count: number;
            plan: components["schemas"]["SessionPlan"];
            /** @description Part of the participant link /c/{checkin_token}; random, 43 characters */
            checkin_token: string;
            checkin_closed_at: string | null;
            /** @description Entered when the check-in is closed */
            participants_present: number | null;
            /** @description The set of recommendations the class uses, chosen when the preparation is finished; rules until then */
            recommendation_set: components["schemas"]["RecommendationSet"];
            /** Format: date-time */
            created_at: string;
        };
        /**
         * @description Status shown to the coach, calculated from the status, the day and the planned end.
         * @enum {string}
         */
        SessionDisplayStatus: "scheduled" | "checkin_open" | "checkin_closed" | "ready" | "completed" | "not_completed";
        SessionPlan: {
            id: number;
            title: string;
            status: components["schemas"]["PlanStatus"];
            display_status: components["schemas"]["PlanDisplayStatus"];
            /** @description Calculated from the plan items */
            duration_sec: number;
            item_count: number;
        };
        /**
         * @description All recommendations of a session in class order. Not paginated: at most one per place of
         *     the plan, so the list is bounded by the plan size (about 20 items).
         */
        SessionRecommendations: {
            session_id: number;
            /**
             * @description The set of this answer; sets are never mixed
             * @default rules
             */
            set?: components["schemas"]["RecommendationSet"];
            status: components["schemas"]["SessionStatus"];
            /** @description Participants present, or the check-ins if more */
            base_count: number;
            checkin_count: number;
            /** @description More than half of the main part has a recommendation: the coach sees a notice */
            most_of_main_part_affected: boolean;
            items: components["schemas"]["RecommendationCard"][];
            /** @description AI set only */
            agent?: components["schemas"]["AgentAnswer"] | null;
        };
        /** @enum {string} */
        SessionScope: "upcoming" | "past";
        /**
         * @description Status stored in the database: open -> closed -> reviewed -> done.
         * @enum {string}
         */
        SessionStatus: "open" | "closed" | "reviewed" | "done";
        SessionSummary: {
            id: number;
            group_name: string;
            /** Format: date-time */
            starts_at: string;
            /**
             * Format: date-time
             * @description Planned end: start + calculated duration of the plan
             */
            ends_at: string;
            status: components["schemas"]["SessionStatus"];
            display_status: components["schemas"]["SessionDisplayStatus"];
            /** @description Number of check-ins received (only the count) */
            checkin_count: number;
            plan: components["schemas"]["SessionPlan"];
        };
        /**
         * @description Only the fields sent change. Plan, group and time only while the check-in is open;
         *     participants present only after the check-in is closed, before "Finish preparation".
         */
        SessionUpdate: {
            plan_id?: number | null;
            group_name?: string | null;
            starts_at?: string | null;
            participants_present?: number | null;
            /**
             * @description A new participants_present recalculates the recommendations and deletes the coach's decisions: with decisions present it is refused (409 decisions_exist) unless true
             * @default false
             */
            confirm_recalculation?: boolean;
        };
        /** @enum {string} */
        Side: "left" | "right" | "both";
        /** @enum {string} */
        StartingPose: "seated" | "standing" | "balance" | "quadruped" | "downward_dog" | "supine" | "prone" | "kneeling" | "front_split";
        Variation: {
            id: number;
            name: string;
            difficulty: number;
            level: components["schemas"]["VariationLevel"];
        };
        /**
         * @description Level of a variation compared with the exercise (business rules v2, two graphs).
         * @enum {string}
         */
        VariationLevel: "same_level" | "easier" | "harder";
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export type operations = Record<string, never>;
