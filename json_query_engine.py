import os
import json
import re
from typing import Dict, List, Any, Tuple, Optional


def load_all_json(data_dir: str) -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = {}
    for fn in sorted(os.listdir(data_dir)):
        if not fn.endswith('.json'):
            continue
        path = os.path.join(data_dir, fn)
        with open(path, 'r', encoding='utf-8') as f:
            try:
                content = json.load(f)
            except Exception as e:
                print(f"Error loading {fn}: {e}")
                continue
        key = os.path.splitext(fn)[0]
        if isinstance(content, dict):
            if all(isinstance(v, dict) for v in content.values()):
                out[key] = list(content.values())
            else:
                out[key] = [content]
        elif isinstance(content, list):
            out[key] = content
        else:
            out[key] = []
    return out


# ---------- Metadata (routing + synonyms) ----------

# File-level entity hints and common field synonyms
FILE_ENTITY_HINTS = {
    'employees': ['employee', 'staff', 'worker', 'teammate'],
    'users': ['user', 'account', 'login', 'system user'],
    'payroll_records': ['payroll', 'salary', 'wage', 'pay period', 'hours worked'],
    'payroll_deductions': ['deduction', 'garnishment', 'retirement'],
    'departments': ['department', 'org unit', 'team'],
    'performance_reviews': ['review', 'performance', 'evaluation', 'rating'],
    'employee_benefits': ['benefits', 'enrollment', 'coverage'],
    'benefits_plans': ['benefit plan', 'insurance', 'health plan', 'plan'],
    'leave_requests': ['leave', 'pto', 'vacation', 'sick'],
    'employee_timesheets': ['timesheet', 'clock in', 'clock out', 'total hours'],
    'employee_training': ['training', 'program', 'certificate'],
    'training_programs': ['training program', 'course'],
    'candidates': ['candidate', 'applicant'],
    'job_applications': ['application', 'job application'],
    'job_positions': ['position', 'job'],
    'job_position_skills': ['position skill', 'job skill'],
    'skills': ['skill'],
    'approvals': ['approval', 'approved'],
    'audit_logs': ['audit', 'log', 'change history'],
    'document_storage': ['document', 'file', 'resume', 'policy'],
}

# Field-level synonyms across files; file-specific overrides come later
GLOBAL_FIELD_SYNONYMS = {
    'user_id': ['user id', 'userid', 'system user id'],
    'employee_id': ['employee id', 'emp id'],
    'status': ['status', 'state'],
    'employment_status': ['employment status', 'active', 'terminated', 'suspended'],
    'hours_worked': ['hours worked', 'hours', 'work hours'],
    'hourly_rate': ['hourly rate', 'rate'],
    'approved_by': ['approved by', 'approver'],
    'approval_date': ['approval date', 'approved on'],
    'department_name': ['department name', 'dept name'],
    'plan_id': ['plan id'],
    'program_id': ['program id'],
    'document_name': ['document name', 'file name'],
}

# File-specific field maps (aliases -> actual field)
FILE_FIELD_MAPS: Dict[str, Dict[str, str]] = {
    'employees': {
        'user id': 'user_id',
        'employee id': 'employee_id',
        'employment status': 'employment_status',
        'status': 'employment_status',
        'manager id': 'manager_id',
    },
    'users': {
        'user id': 'user_id',
        'first name': 'first_name',
        'last name': 'last_name',
        'status': 'status',
        'role': 'role',
    },
    'payroll_records': {
        'employee id': 'employee_id',
        'hours worked': 'hours_worked',
        'hourly rate': 'hourly_rate',
        'status': 'status',
        'approved by': 'approved_by',
    },
    'performance_reviews': {
        'employee id': 'employee_id',
        'overall rating': 'overall_rating',
        'status': 'status',
    },
    'employee_benefits': {
        'employee id': 'employee_id',
        'plan id': 'plan_id',
        'status': 'status',
    },
    'benefits_plans': {
        'plan id': 'plan_id',
        'plan name': 'plan_name',
        'status': 'status',
    },
    'leave_requests': {
        'employee id': 'employee_id',
        'leave type': 'leave_type',
        'status': 'status',
        'approved by': 'approved_by',
    },
    'employee_timesheets': {
        'employee id': 'employee_id',
        'total hours': 'total_hours',
        'status': 'status',
    },
    'employee_training': {
        'employee id': 'employee_id',
        'program id': 'program_id',
        'status': 'status',
    },
    'candidates': {
        'candidate id': 'candidate_id',
        'status': 'status',
    },
    'document_storage': {
        'document id': 'document_id',
        'employee id': 'employee_id',
        'status': 'status',
        'document name': 'document_name',
    },
}

STATUS_NORMALIZATION = {
    'active': 'active',
    'inactive': 'inactive',
    'terminated': 'terminated',
    'suspended': 'suspended',
    'approved': 'approved',
    'pending': 'pending',
    'draft': 'draft',
    'completed': 'completed',
    'in progress': 'in_progress',
}


def choose_candidate_files(query: str) -> List[str]:
    q = query.lower()
    hits: List[Tuple[str, int]] = []
    for fname, keywords in FILE_ENTITY_HINTS.items():
        score = sum(1 for kw in keywords if kw in q)
        if score:
            hits.append((fname, score))
    if not hits:
        return list(FILE_ENTITY_HINTS.keys())
    hits.sort(key=lambda x: x[1], reverse=True)
    return [h[0] for h in hits]


def map_field_for_file(file_key: str, requested_field: str) -> Optional[str]:
    requested_field = requested_field.lower().strip()
    fmap = FILE_FIELD_MAPS.get(file_key, {})
    if requested_field in fmap:
        return fmap[requested_field]
    for actual, syns in GLOBAL_FIELD_SYNONYMS.items():
        if requested_field in syns or requested_field == actual:
            return actual
    rs = requested_field.replace(' ', '')
    for actual in list(fmap.values()) + list(GLOBAL_FIELD_SYNONYMS.keys()):
        if rs == actual.replace('_', ''):
            return actual
    return None


def extract_requested_field(query: str) -> Optional[str]:
    q = query.lower()
    patterns = [
        r"user\s*id",
        r"employee\s*id",
        r"hours?\s*worked",
        r"hourly\s*rate",
        r"overall\s*rating",
        r"status",
        r"document\s*name",
        r"department\s*name",
    ]
    for pat in patterns:
        m = re.search(pat, q)
        if m:
            return m.group(0)
    if 'user' in q and 'id' in q:
        return 'user id'
    return None


def extract_conditions(query: str) -> Dict[str, Any]:
    q = query.lower()
    conds: Dict[str, Any] = {}


    for human, canonical in STATUS_NORMALIZATION.items():
        if human in q:
            conds.setdefault('__status_like__', set()).add(canonical)


    m_emp = re.search(r"employee\s*id\s*(=|is|:)?\s*(\d+)", q)
    if m_emp:
        conds['employee_id'] = m_emp.group(2)
    m_usr = re.search(r"user\s*id\s*(=|is|:)?\s*(\d+)", q)
    if m_usr:
        conds['user_id'] = m_usr.group(2)

    return conds


def pick_status_field(file_key: str) -> str:
    if file_key == 'employees':
        return 'employment_status'
    return 'status'



def record_matches_conditions(file_key: str, rec: Dict[str, Any], conds: Dict[str, Any]) -> bool:
    status_field = pick_status_field(file_key)

    for k in ('employee_id', 'user_id'):
        if k in conds:
            if str(rec.get(k)) != str(conds[k]):
                return False
    if '__status_like__' in conds:
        allowed = conds['__status_like__']
        v = rec.get(status_field)
        if v is None:
            v = rec.get('status')
        if v is None:
            return False
        if str(v).lower() not in allowed:
            return False

    return True


def run_query(json_data: Dict[str, List[Dict[str, Any]]], query: str, limit: int = 25) -> Dict[str, Any]:
    candidates = choose_candidate_files(query)
    requested_field_raw = extract_requested_field(query)
    conds = extract_conditions(query)

    results: List[Dict[str, Any]] = []

    for file_key in candidates:
        records = json_data.get(file_key, [])
        if not records:
            continue

        requested_field = None
        if requested_field_raw:
            requested_field = map_field_for_file(file_key, requested_field_raw)

        status_field = pick_status_field(file_key)

        for rec in records:
            if not record_matches_conditions(file_key, rec, conds):
                continue
            out_item: Dict[str, Any] = {
                'source': f'{file_key}.json',
            }
            if requested_field:
                out_item['requested_field'] = requested_field
                out_item['value'] = rec.get(requested_field)
            else:
                out_item['record'] = rec


            for k in ('employee_id', 'user_id', 'status', status_field):
                if k in rec and k not in out_item:
                    out_item[k] = rec[k]

            results.append(out_item)
            if len(results) >= limit:
                break
        if len(results) >= limit:
            break

    return {
        'query': query,
        'candidates_considered': candidates,
        'results': results
    }


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='JSON Query Engine')
    parser.add_argument('--data_dir', type=str, required=True, help='Directory containing *.json files')
    parser.add_argument('--query', type=str, required=True, help='Natural language query')
    parser.add_argument('--limit', type=int, default=25)
    args = parser.parse_args()

    data = load_all_json(args.data_dir)
    resp = run_query(data, args.query, limit=args.limit)
    print(json.dumps(resp, indent=2))
