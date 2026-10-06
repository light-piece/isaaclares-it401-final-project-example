import re
from html import unescape

import pytest
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from app import create_app
from tests.test_persisted_bind_reviews import app, client, create_review, workflow_action
from tests.test_bind_workflow_interface import VALID_PLAN


def build_review(client):
    detail = create_review(client).headers['Location']
    url = f'{detail}/workflow'
    workflow_action(client, url)
    workflow_action(client, url)
    workflow_action(client, url, finding='unrestricted-recursion')
    workflow_action(client, url, explanation='Unrestricted recursion lets unintended clients abuse capacity.')
    return detail, url


def test_partial_draft_can_be_saved_and_resumed_after_restart(app, client):
    detail, url = build_review(client)
    response = workflow_action(client, url, draft_intent='save', inventory='[dns]\nbind-lab', remediation='- hosts: dns')
    assert response.status_code == 200
    assert b'Draft saved' in response.data
    restarted = create_app('testing', {'SQLALCHEMY_DATABASE_URI': app.config['SQLALCHEMY_DATABASE_URI']}).test_client()
    page = unescape(restarted.get(url).data.decode())
    assert '[dns]\nbind-lab' in page
    assert '- hosts: dns' in page
    assert 'Validate Remediation Plan concepts' in page
    assert b'Unfinished inventory and Remediation Plan saved' in restarted.get(detail).data


def test_descriptions_do_not_substitute_for_remediation_concepts(client):
    _, url = build_review(client)
    plan = dict(VALID_PLAN, remediation='''- hosts: dns
  tasks:
    - name: recursion no; named.conf bind9 reload
      lineinfile: {path: /tmp/unrelated, line: hello}
    - service: {name: unrelated, state: started}
''')
    response = workflow_action(client, url, **plan)
    assert response.status_code == 422
    assert b'Include the BIND concept recursion no' in response.data
    assert b'Identify the BIND named.conf options file' in response.data
    assert b'Include a bounded bind9 reload or restart' in response.data
    assert 'path: /tmp/unrelated' in unescape(response.data.decode())


def test_inventory_must_place_only_the_inspected_system_in_dns(client):
    _, url = build_review(client)
    response = workflow_action(client, url, **dict(VALID_PLAN, inventory='[dns]\nproduction.example\n[other]\nbind-lab ansible_connection=local'))
    assert response.status_code == 422
    assert b'only bind-lab' in response.data


@pytest.mark.parametrize('old,new,feedback', [
    ('hosts: dns', 'hosts: all', 'Target only the dns'),
    ('recursion no;', 'recursion yes;', 'Include the BIND concept recursion no'),
    ('/etc/bind/named.conf.options', '/tmp/other', 'Identify the BIND named.conf options file'),
    ('name: bind9', 'name: nginx', 'Include a bounded bind9 reload or restart'),
    ('state: reloaded', 'state: started', 'Include a bounded bind9 reload or restart'),
])
def test_missing_concept_leaves_draft_editable(client, old, new, feedback):
    detail, url = build_review(client)
    before = client.get(detail).data
    plan = dict(VALID_PLAN, remediation=VALID_PLAN['remediation'].replace(old, new))
    response = workflow_action(client, url, **plan)
    assert response.status_code == 422
    assert feedback in response.data.decode()
    assert plan['remediation'] in unescape(response.data.decode())
    assert b'Save unfinished draft' in response.data
    assert client.get(detail).data == before


@pytest.mark.parametrize('service', ['service', 'ansible.builtin.service'])
def test_flexible_yaml_advances_and_records_audit(client, service):
    detail, url = build_review(client)
    remediation = f'''---
- tasks:
    - ansible.builtin.lineinfile: {{line: 'recursion   no ;', path: /etc/bind/named.conf.options}}
    - {service}: {{state: restarted, name: bind9}}
  hosts: "dns"
'''
    response = workflow_action(client, url, **dict(VALID_PLAN, remediation=remediation))
    assert response.status_code == 200
    assert b'Remediation Plan ready for impact review' in response.data
    assert b'Save unfinished draft' not in response.data
    assert b'Inventory, Remediation Plan, and Rollback Plan validated' in client.get(detail).data


@pytest.mark.parametrize('extra', [
    '\n    - shell: echo unsafe',
    '\n    - command: echo unrelated',
    '\n    - ansible.builtin.raw: echo unsafe',
    '\n    - include_tasks: arbitrary.yml',
    '\n      delegate_to: production.example',
])
def test_unbounded_content_cannot_advance_or_register_a_command(client, extra):
    detail, url = build_review(client)
    before = client.get(detail).data
    response = workflow_action(client, url, **dict(VALID_PLAN, remediation=VALID_PLAN['remediation'] + extra), command='echo unsafe')
    assert response.status_code == 422
    assert b'bounded configuration and service modules' in response.data
    assert client.get(detail).data == before


def test_draft_token_cannot_skip_inspection_and_finding(client):
    _, built_url = build_review(client)
    token = re.search(rb'name="action" value="(br1\.[^"]+)"', client.get(built_url).data).group(1).decode()
    detail = create_review(client, 'Uninspected review').headers['Location']
    url = f'{detail}/workflow'
    before = client.get(detail).data
    response = client.post(f'{url}/actions', data={'action': token, **VALID_PLAN})
    assert response.status_code == 409
    assert b'Start the controlled local lab' in response.data
    assert client.get(detail).data == before


@pytest.mark.parametrize('intent', ['save', 'validate'])
def test_failed_draft_commit_preserves_previous_draft_stage_and_audit(client, monkeypatch, intent):
    detail, url = build_review(client)
    workflow_action(client, url, draft_intent='save', inventory='previous draft')
    before = client.get(detail).data

    def fail_commit():
        db.session.flush()
        raise SQLAlchemyError('transaction failed')

    monkeypatch.setattr(db.session, 'commit', fail_commit)
    response = workflow_action(client, url, draft_intent=intent, **VALID_PLAN)
    assert response.status_code == 503
    assert b'previous draft' in client.get(url).data
    assert b'Validate Remediation Plan concepts' in client.get(url).data
    assert client.get(detail).data == before


def test_command_bearing_module_argument_is_rejected(client):
    detail, url = build_review(client)
    before = client.get(detail).data
    remediation = VALID_PLAN['remediation'].replace("line: 'recursion no;'", "line: 'recursion no;'\n        validate: /usr/bin/touch /tmp/unrelated %s")
    response = workflow_action(client, url, **dict(VALID_PLAN, remediation=remediation))
    assert response.status_code == 422
    assert b'bounded configuration and service modules' in response.data
    assert client.get(detail).data == before
