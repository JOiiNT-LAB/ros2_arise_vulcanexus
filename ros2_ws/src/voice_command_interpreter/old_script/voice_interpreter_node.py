import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped
import whisper
import pyaudio
import numpy as np
import time
import re
from scipy.spatial.transform import Rotation as R

class VoiceCommandInterpreter(Node):
    def __init__(self):
        super().__init__('voice_command_interpreter')

        self.get_logger().info("Loading Whisper 'base' model. This may take a while...")
        self.whisper_model = whisper.load_model("base") # Carica il modello Whisper 'base'
        self.get_logger().info("Whisper model loaded.")

        self.target_pose_publisher = self.create_publisher(PoseStamped, '/set_target_pose', 10)

        # --- Audio Recording Settings ---
        self.form_1 = pyaudio.paInt16
        self.chans = 1
        self.samp_rate = 16000
        self.chunk = 1024
        self.record_seconds = 10 # Tornato a 10 secondi per maggiore tolleranza

        self.audio = pyaudio.PyAudio()
        self.stream = None

        # Define a safe default or "Home" pose
        self.SAFE_HOME_POSE = {
            'x': 0.3,  # Example: 30 cm forward from the base
            'y': 0.5,
            'z': 0.9,  # Example: 80 cm height
            'qx': -1.0,
            'qy': 0.0,
            'qz': 0.0,
            'qw': 0.0 # No rotation
        }
        self.last_valid_pose = self.SAFE_HOME_POSE.copy() # Initialize with a safe pose

        self.get_logger().info("Voice Command Interpreter Node ready.")
        self.get_logger().info(f"Listening for commands. Will record for {self.record_seconds} seconds per attempt.")
        self.get_logger().info(f"Robot will start in safe home pose: X={self.SAFE_HOME_POSE['x']}, Y={self.SAFE_HOME_POSE['y']}, Z={self.SAFE_HOME_POSE['z']}")

        self.create_timer(1.0, self.listen_for_command)

    def listen_for_command(self):
        self.get_logger().info("Say a command now...")
        frames = []
        try:
            self.stream = self.audio.open(format=self.form_1, rate=self.samp_rate,
                                        channels=self.chans, input=True,
                                        frames_per_buffer=self.chunk)
            
            for _ in range(0, int(self.samp_rate / self.chunk * self.record_seconds)):
                data = self.stream.read(self.chunk)
                frames.append(data)
            
        except OSError as e:
            self.get_logger().error(f"Error opening audio stream: {e}. Is a microphone connected and accessible?")
            if self.stream is not None:
                self.stream.stop_stream()
                self.stream.close()
            self.stream = None
            return

        finally:
            if self.stream is not None:
                self.stream.stop_stream()
                self.stream.close()
            self.stream = None

        audio_data = np.frombuffer(b''.join(frames), dtype=np.int16).flatten().astype(np.float32) / 32768.0

        self.get_logger().info("Transcribing audio...")
        try:
            # Changed language to "en" for English commands
            result = self.whisper_model.transcribe(audio_data, fp16=False, language="en")
            transcribed_text = result["text"]
            self.get_logger().info(f"Heard: \"{transcribed_text}\"")

            self.process_command(transcribed_text)

        except Exception as e:
            self.get_logger().error(f"Error during transcription: {e}")

    def process_command(self, text_command: str):
        """
        Processes the transcribed text to extract position and orientation.
        Uses simple regex/rule-based NLU for NUC efficiency.
        """
        # Convert to lowercase for easier matching
        text_command = text_command.lower()
        self.get_logger().info(f"Original Transcribed: \"{text_command}\"")

        # --- Normalization/Cleaning Phase for better matching ---
        # Replace common terms that Whisper might transcribe poorly or for simpler regex
        text_command = text_command.replace("a x", "x") # still useful if someone says "a x"
        text_command = text_command.replace("a y", "y")
        text_command = text_command.replace("a z", "z")
        text_command = text_command.replace("point zero", ".0") # For number parsing
        text_command = text_command.replace("point", ".")
        text_command = text_command.replace("minus", "-") # For negative numbers
        
        self.get_logger().info(f"Normalized Command: \"{text_command}\"")

        target_pose = PoseStamped()
        target_pose.header.frame_id = "base_link" # Assume commands are in base_link frame
        target_pose.header.stamp = self.get_clock().now().to_msg()

        # Initialize with the last valid pose, NOT with 0,0,0
        x, y, z = self.last_valid_pose['x'], self.last_valid_pose['y'], self.last_valid_pose['z']
        qx, qy, qz, qw = self.last_valid_pose['qx'], self.last_valid_pose['qy'], self.last_valid_pose['qz'], self.last_valid_pose['qw']

        # --- Logic for Incremental Commands (Added or Modified) ---
        move_step = 0.1 # 10 cm
        angle_step = 15 # 15 degrees

        # Relative movement commands (incremental to current pose)
        # Use a "not in" check to prioritize specific "move by" commands if they are added later
        if "move forward" in text_command and "by" not in text_command:
            x += move_step
            self.get_logger().info(f"Moving forward by {move_step}m.")
        elif "move backward" in text_command:
            x -= move_step
            self.get_logger().info(f"Moving backward by {move_step}m.")
        elif "move right" in text_command and "rotate" not in text_command:
            y -= move_step # Typically Y negative for "right" if X is forward
            self.get_logger().info(f"Moving right by {move_step}m.")
        elif "move left" in text_command and "rotate" not in text_command:
            y += move_step # Typically Y positive for "left" if X is forward
            self.get_logger().info(f"Moving left by {move_step}m.")
        elif "move up" in text_command:
            z += move_step
            self.get_logger().info(f"Moving up by {move_step}m.")
        elif "move down" in text_command:
            z -= move_step
            self.get_logger().info(f"Moving down by {move_step}m.")
        elif "go home" in text_command or "home position" in text_command:
            x, y, z = self.SAFE_HOME_POSE['x'], self.SAFE_HOME_POSE['y'], self.SAFE_HOME_POSE['z']
            qx, qy, qz, qw = self.SAFE_HOME_POSE['qx'], self.SAFE_HOME_POSE['qy'], self.SAFE_HOME_POSE['qz'], self.SAFE_HOME_POSE['qw']
            self.get_logger().info("Moving to safe home position.")


        # --- Absolute Coordinate Extraction (X, Y, Z) ---
        def parse_float_from_speech(match_obj_local):
            if match_obj_local:
                # Re-check replacements for potential variations like "oh point five" -> "0.5"
                num_str = match_obj_local.group(2).replace(' ', '').replace('point', '.').replace('minus', '-')
                # Handle "zero point five" -> "0.5" etc.
                if num_str.startswith("oh."): # Whisper sometimes transcribes "oh point five"
                    num_str = "0" + num_str[1:]
                try:
                    return float(num_str)
                except ValueError:
                    self.get_logger().warn(f"Could not parse number from '{num_str}' in command: '{text_command}'")
            return None

        # Regex for "x number", "y number", "z number"
        # Removed "ics" as it's not relevant for English commands
        match_x = re.search(r'(x)\s*(-?\d+\.?\d*|\d+[\s\-\.]?\d*)', text_command)
        match_y = re.search(r'(y)\s*(-?\d+\.?\d*|\d+[\s\-\.]?\d*)', text_command)
        match_z = re.search(r'(z)\s*(-?\d+\.?\d*|\d+[\s\-\.]?\d*)', text_command)
        
        # Absolute coordinates overwrite incremental commands if present
        if match_x:
            val = parse_float_from_speech(match_x)
            if val is not None: x = val
            self.get_logger().info(f"Setting X to {x}")
        if match_y:
            val = parse_float_from_speech(match_y)
            if val is not None: y = val
            self.get_logger().info(f"Setting Y to {y}")
        if match_z:
            val = parse_float_from_speech(match_z)
            if val is not None: z = val
            self.get_logger().info(f"Setting Z to {z}")

        # --- Rotations (Absolute or Incremental) ---
        # Simple rotation around Z-axis (yaw)
        # Added "rotate" to the match condition to avoid conflicts with "move right/left"
        if ("rotate right" in text_command or "turn right" in text_command) and "by" not in text_command:
            # Rotate by a fixed step
            current_angle = R.from_quat([qx, qy, qz, qw]).as_euler('zyx', degrees=True)[0] # Get current yaw
            delta_angle = -angle_step # Negative for right (clockwise)
            new_rotation = R.from_euler('z', current_angle + delta_angle, degrees=True)
            qx, qy, qz, qw = new_rotation.as_quat()
            self.get_logger().info(f"Rotating right by default {abs(delta_angle)} degrees.")

        elif ("rotate left" in text_command or "turn left" in text_command) and "by" not in text_command:
            current_angle = R.from_quat([qx, qy, qz, qw]).as_euler('zyx', degrees=True)[0]
            delta_angle = angle_step # Positive for left (counter-clockwise)
            new_rotation = R.from_euler('z', current_angle + delta_angle, degrees=True)
            qx, qy, qz, qw = new_rotation.as_quat()
            self.get_logger().info(f"Rotating left by default {abs(delta_angle)} degrees.")

        # Rotation by specific degrees (e.g., "rotate right by ninety degrees")
        angle_match_right = re.search(r'(rotate|turn)\s*right\s*(by|for)\s*(\d+)\s*degrees', text_command)
        angle_match_left = re.search(r'(rotate|turn)\s*left\s*(by|for)\s*(\d+)\s*degrees', text_command)

        if angle_match_right:
            try:
                current_angle = R.from_quat([qx, qy, qz, qw]).as_euler('zyx', degrees=True)[0]
                delta_angle = -float(angle_match_right.group(3)) # Negative for right
                new_rotation = R.from_euler('z', current_angle + delta_angle, degrees=True)
                qx, qy, qz, qw = new_rotation.as_quat()
                self.get_logger().info(f"Rotating right by {abs(delta_angle)} degrees as specified.")
            except ValueError:
                self.get_logger().warn("Could not parse angle for right rotation. Using default.")
        elif angle_match_left:
            try:
                current_angle = R.from_quat([qx, qy, qz, qw]).as_euler('zyx', degrees=True)[0]
                delta_angle = float(angle_match_left.group(3)) # Positive for left
                new_rotation = R.from_euler('z', current_angle + delta_angle, degrees=True)
                qx, qy, qz, qw = new_rotation.as_quat()
                self.get_logger().info(f"Rotating left by {abs(delta_angle)} degrees as specified.")
            except ValueError:
                self.get_logger().warn("Could not parse angle for left rotation. Using default.")

        elif "point up" in text_command:
            # Example: rotate to point the tool's X-axis (forward) upwards (Z)
            # From default frame (X forward, Y left, Z up) to (X up, Y forward, Z left)
            # This is a pitch of -90 degrees around the TOOL's Y-axis (not base_link)
            # If the robot is already in a neutral pose, this might mean a pitch on the base_link
            r = R.from_euler('y', -90, degrees=True) # Assuming robot moves on X-Y plane and pitches around Y
            qx, qy, qz, qw = r.as_quat()
            self.get_logger().info("Setting orientation to point upwards.")
        
        # Set the pose in the message
        target_pose.pose.position.x = x
        target_pose.pose.position.y = y
        target_pose.pose.position.z = z
        target_pose.pose.orientation.x = qx
        target_pose.pose.orientation.y = qy
        target_pose.pose.orientation.z = qz
        target_pose.pose.orientation.w = qw

        # --- FINAL SAFETY CHECK ---
        # Prevent (0,0,0) pose (or any other dangerous pose)
        if (target_pose.pose.position.x == 0.0 and
            target_pose.pose.position.y == 0.0 and
            target_pose.pose.position.z == 0.0):
            
            self.get_logger().warn("Attempted to set target pose to (0,0,0). Publishing safe home pose instead.")
            # Overwrite with safe home pose
            target_pose.pose.position.x = self.SAFE_HOME_POSE['x']
            target_pose.pose.position.y = self.SAFE_HOME_POSE['y']
            target_pose.pose.position.z = self.SAFE_HOME_POSE['z']
            target_pose.pose.orientation.x = self.SAFE_HOME_POSE['qx']
            target_pose.pose.orientation.y = self.SAFE_HOME_POSE['qy']
            target_pose.pose.orientation.z = self.SAFE_HOME_POSE['qz']
            target_pose.pose.orientation.w = self.SAFE_HOME_POSE['qw']
            
        else:
            # Update last_valid_pose only if the current pose is safe and valid
            self.last_valid_pose = {
                'x': target_pose.pose.position.x,
                'y': target_pose.pose.position.y,
                'z': target_pose.pose.position.z,
                'qx': target_pose.pose.orientation.x,
                'qy': target_pose.pose.orientation.y,
                'qz': target_pose.pose.orientation.z,
                'qw': target_pose.pose.orientation.w
            }

        self.get_logger().info(
            f"Parsed Command: Pos({target_pose.pose.position.x:.3f}, {target_pose.pose.position.y:.3f}, {target_pose.pose.position.z:.3f}), Ori({target_pose.pose.orientation.x:.3f}, {target_pose.pose.orientation.y:.3f}, {target_pose.pose.orientation.z:.3f}, {target_pose.pose.orientation.w:.3f})"
        )
        self.target_pose_publisher.publish(target_pose)


def main(args=None):
    rclpy.init(args=args)
    node = VoiceCommandInterpreter()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('Voice Command Interpreter interrupted by user.')
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()