import http.client,json,sqlite3,threading,unittest
from http.server import ThreadingHTTPServer
from datetime import datetime,timezone
from ncap_p0.organization import *
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
class OperationalApiTests(unittest.TestCase):
 def setUp(self):
  self.connection=sqlite3.connect(':memory:',check_same_thread=False);self.connection.execute('PRAGMA foreign_keys=ON');self.store=SQLiteGovernanceStore(self.connection);self.limits=SnapshotStorageLimits(max_active_snapshots=10,max_items_per_snapshot=100,max_total_items=100,max_total_estimated_bytes=10000)
 def tearDown(self):self.connection.close()
 def add_snapshot(self,sid,items,bytes_):
  values=[{'action_id':'a','message_id':f'm-{sid}-{i}'} for i in range(items)];self.store.create_anti_entropy_snapshot(snapshot_id=sid,request_message_id='r',correlation_id='c',signer_id='s',snapshot_digest='d',batch_size=2,items=values,created_at='2026-01-01T00:00:00Z',expires_at='2027-01-01T00:00:00Z',estimated_bytes=bytes_)
 def test_prometheus_format_contains_gauges_counters_limits_ratios(self):
  self.add_snapshot('s1',4,500);text=prometheus_snapshot_metrics(self.store,self.limits)
  self.assertIn('# TYPE ncap_snapshot_active_snapshots gauge',text);self.assertIn('ncap_snapshot_active_snapshots 1',text);self.assertIn('# TYPE ncap_snapshot_created_total counter',text);self.assertIn('ncap_snapshot_limit_max_active_snapshots 10',text);self.assertIn('ncap_snapshot_utilization_snapshots_ratio 0.100000',text)
 def test_health_levels(self):
  healthy=snapshot_health(self.store,self.limits,now=NOW);self.assertEqual(healthy['status'],'HEALTHY')
  self.add_snapshot('s1',70,7000);degraded=snapshot_health(self.store,self.limits,now=NOW);self.assertEqual(degraded['status'],'DEGRADED')
  self.store.delete_anti_entropy_snapshot('s1');self.add_snapshot('s2',95,9500);critical=snapshot_health(self.store,self.limits,now=NOW);self.assertEqual(critical['status'],'CRITICAL')
 def test_pressure_signal_degrades_even_below_ratio(self):
  self.store.increment_snapshot_metric('deleted_pressure_total');self.assertEqual(snapshot_health(self.store,self.limits,now=NOW)['status'],'DEGRADED')
 def test_http_endpoints_and_status_codes(self):
  handler=make_operational_handler(self.store,self.limits);server=ThreadingHTTPServer(('127.0.0.1',0),handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();host,port=server.server_address
  try:
   conn=http.client.HTTPConnection(host,port);conn.request('GET','/metrics');resp=conn.getresponse();body=resp.read().decode();self.assertEqual(resp.status,200);self.assertIn('text/plain',resp.getheader('Content-Type'));self.assertIn('ncap_snapshot_active_snapshots',body)
   conn.request('GET','/health');resp=conn.getresponse();health=json.loads(resp.read());self.assertEqual(resp.status,200);self.assertEqual(health['status'],'HEALTHY')
   self.add_snapshot('critical',95,9500);conn.request('GET','/health');resp=conn.getresponse();health=json.loads(resp.read());self.assertEqual(resp.status,503);self.assertEqual(health['status'],'CRITICAL')
   conn.request('GET','/missing');resp=conn.getresponse();resp.read();self.assertEqual(resp.status,404);conn.close()
  finally:server.shutdown();server.server_close();thread.join(timeout=2)
if __name__=='__main__':unittest.main()
