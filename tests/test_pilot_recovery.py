import pytest
from scripts.pilot import tunnel_invalid, delivery_mode, runtime_capture_state


def test_tunnel_rejection_after_registration_requires_recovery():
    assert tunnel_invalid('Registered tunnel connection\nUnauthorized: Tunnel not found')
    assert not tunnel_invalid('Tunnel not found\nRegistered tunnel connection')
    assert not tunnel_invalid('Registered tunnel connection\nRetrying connection')


def test_recovery_does_not_relax_gateway_configuration():
    assert delivery_mode({})=='cloudflare_email'
    assert delivery_mode({'gateway_mode':'app_login'})=='app_login'
    with pytest.raises(RuntimeError):delivery_mode({'gateway_mode':'public'})


def test_readiness_does_not_call_loading_or_delayed_capture_running():
    assert runtime_capture_state({'state':'starting'})[:2]==('starting',False)
    assert runtime_capture_state({'state':'delayed'})[:2]==('delayed',False)
    assert runtime_capture_state({'state':'failed'})[:2]==('failed',False)
    assert runtime_capture_state({'state':'ready'})==('running',True,None)
