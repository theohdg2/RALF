# Import the time library
import time
# Import the wumons library
import wumons
# Import the wumons library - distance
from wumons_i2c.dfr_urm09 import DFRobot_URM09
import random
#   Connect the four possible servos
wumons_servo0 = wumons.Servo(wumons.board.GP0)
wumons_servo1 = wumons.Servo(wumons.board.GP1)
wumons_servo2 = wumons.Servo(wumons.board.GP2)
wumons_servo3 = wumons.Servo(wumons.board.GP3)
#   Connect the four possible motors
wumons_motor1 = wumons.DCMotor(wumons.board.GP20, wumons.board.GP21)
wumons_motor2 = wumons.DCMotor(wumons.board.GP10, wumons.board.GP11)
wumons_motor3 = wumons.DCMotor(wumons.board.GP14, wumons.board.GP15)
wumons_motor4 = wumons.DCMotor(wumons.board.GP12, wumons.board.GP13)
# Connect the distance sensor
distance_sensor = DFRobot_URM09(wumons.i2c)
#   Connect the three possible sensors
wumons_sensor26 = wumons.Sensor(wumons.board.GP26)
wumons_sensor27 = wumons.Sensor(wumons.board.GP27)
wumons_sensor28 = wumons.Sensor(wumons.board.GP28)




wumons_servo1.set_pulse_width_range(300,1900)
wumons_motor2.set_speed(0)
angle = 90
wumons_servo1.set_angle(angle)
while True:
#   print('------------------------------------------')
#   print("valeur de l'angle")
#   print(angle)
#   print('Valeur de la distance')
#   print(distance_sensor.get_distance())
#   print('Valeur du bouton')
#   print(wumons_sensor28.get_value())
  print('Valeur de luminosité')
  print(wumons_sensor26.get_value())
#   print('------------------------------------------')
  time.sleep(0.3)