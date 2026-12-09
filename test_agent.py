import os
import tempfile
import unittest
from unittest.mock import patch
import agent

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old = agent.DB
        agent.DB = os.path.join(self.temp.name, 'test.db')
    def tearDown(self):
        agent.DB = self.old
        self.temp.cleanup()
    def test_empty(self):
        self.assertEqual(agent.history(1), [])
    def test_reject_unknown(self):
        with self.assertRaises(ValueError): agent.store({'command':'drive'})
    def test_reject_bad_value(self):
        with self.assertRaises(ValueError): agent.store({'battery_pct':101})
    def test_roundtrip(self):
        agent.store({'sensor_ok':False,'speed_mps':0})
        self.assertEqual(agent.history(1)[0]['values'], {'sensor_ok':False,'speed_mps':0})
    @patch('agent.chat', return_value='latest')
    def test_no_data_answer(self, mock):
        self.assertEqual(agent.ask('Current status?')['records'],0)
    @patch('agent.chat', side_effect=['history','Sensor reported a fault.'])
    def test_tool_dispatch(self, mock):
        agent.store({'sensor_ok':False})
        answer = agent.ask('Recent faults?')
        self.assertEqual(answer['tool'],'history')
        self.assertEqual(answer['records'],1)

if __name__ == '__main__': unittest.main()
