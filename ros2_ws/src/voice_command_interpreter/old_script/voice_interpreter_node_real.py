import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped, TransformStamped # Import TransformStamped
import whisper
import pyaudio
import numpy as np
import time
import re
from scipy.spatial.transform import Rotation as R

# tf2_ros imports for listening to transforms
import tf2_ros
from tf2_ros.buffer import Buffer
from tf2_ros.transform_listener import TransformListener
from tf2_ros import ExtrapolationException

class VoiceCommandInterpreter(Node):
    def __init__(self):
        super().__init__('voice_command_interpreter')

        self.get_logger().info("Loading Whisper 'base' model. This may take a while...")
        self.whisper_model = whisper.load_model("base")
        self.get_logger().info("Whisper model loaded.")

        # --- Publisher updated to /target_cartesian_pose ---
        self.target_pose_publisher = self.create_publisher(PoseStamped, '/target_cartesian_pose', 10)

        # --- Audio Recording Settings ---
        self.form_1 = pyaudio.paInt16
        self.chans = 1
        self.samp_rate = 16000
        self.chunk = 1024
        self.record_seconds = 3

        self.audio = pyaudio.PyAudio()
        self.stream = None

        # --- TF2 Listener for current robot pose ---
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.get_logger().info("Listening to TF for current robot pose (base_link -> tool0).")

        # Current robot state (obtained from TF)
        self.current_end_effector_pose = None # This will store the PoseStamped from TF
        # Flag to indicate if we've successfully received an initial pose from TF
        self.initial_pose_received = False 

        self.get_logger().info("Voice Command Interpreter Node ready.")
        self.get_logger().info(f"Listening for commands. Will record for {self.record_seconds} seconds per attempt.")
        # Removed any log messages about starting in a safe home pose

        # Timer to continuously update current pose from TF
        self.create_timer(0.1, self.update_current_pose_from_tf) 
        # Timer to listen for voice commands
        self.create_timer(1.0, self.listen_for_command)


    def update_current_pose_from_tf(self):
        """
        Periodically updates the robot's current end-effector pose by looking up the TF transform.
        """
        try:
            # Look up the transform from base_link to tool0
            # Use rclpy.time.Time() for the latest available transform
            transform: TransformStamped = self.tf_buffer.lookup_transform(
                'base_link', 'tool0', rclpy.time.Time()
            )

            # Convert TransformStamped to PoseStamped
            current_pose_msg = PoseStamped()
            current_pose_msg.header = transform.header
            current_pose_msg.header.frame_id = 'base_link' # Ensure frame_id is base_link

            current_pose_msg.pose.position.x = transform.transform.translation.x
            current_pose_msg.pose.position.y = transform.transform.translation.y
            current_pose_msg.pose.position.z = transform.transform.translation.z

            current_pose_msg.pose.orientation.x = transform.transform.rotation.x
            current_pose_msg.pose.orientation.y = transform.transform.rotation.y
            current_pose_msg.pose.orientation.z = transform.transform.rotation.z
            current_pose_msg.pose.orientation.w = transform.transform.rotation.w

            self.current_end_effector_pose = current_pose_msg
            if not self.initial_pose_received:
                self.get_logger().info("Initial robot pose received from TF.")
                self.initial_pose_received = True

        except ExtrapolationException as ex:
            # This is common if the TF tree isn't yet fully populated or updates are slow
            # self.get_logger().warn(f"TF extrapolation error: {ex}") # Uncomment for debugging
            pass
        except Exception as e:
            self.get_logger().error(f"Could not get transform from base_link to tool0: {e}")
            self.initial_pose_received = False # Reset if TF lookup fails


    def listen_for_command(self):
        # Only proceed if we have a current robot pose from TF
        if not self.initial_pose_received:
            self.get_logger().warn("Waiting for initial robot pose from TF before listening for commands.")
            return

        self.get_logger().info("Say a command now...")
        frames = []
        try:
            self.stream = self.audio.open(format=self.form_1, rate=self.samp_rate,
                                        channels=self.chans, input=True,
                                        frames_per_buffer=self.chunk)
            
            for _ in range(0, int(self.s3amp_rate / self.chunk * self.record_seconds)):
                data = self.stream.read(self.chunk)
                frames.append(data)
            
        except OSError as e:
            self.get_logger().error(f"Error opening audio stream: {e}. Is a microphone connected and accessible? Retrying...")
            if self.stream is not None:
                self.stream.stop_stream()
                self.stream.close()
            self.stream = None
            return # Skip transcription if audio stream failed

        finally:
            if self.stream is not None:
                self.stream.stop_stream()
                self.stream.close()
            self.stream = None

        audio_data = np.frombuffer(b''.join(frames), dtype=np.int16).flatten().astype(np.float32) / 32768.0

        self.get_logger().info("Transcribing audio...")
        try:
            result = self.whisper_model.transcribe(audio_data, fp16=False, language="en")
            transcribed_text = result["text"]
            self.get_logger().info(f"Heard: \"{transcribed_text}\"")

            self.process_command(transcribed_text)

        except Exception as e:
            self.get_logger().error(f"Error during transcription: {e}")

    def process_command(self, text_command: str):
        """
        Processes the transcribed text to extract position and orientation.
        Commands are based on the robot's current end-effector pose, obtained from TF.
        """
        # Crucial check: if no current pose received, we can't process commands
        if self.current_end_effector_pose is None:
            self.get_logger().warn("No current end-effector pose available from TF. Cannot process command.")
            return

        text_command = text_command.lower()
        self.get_logger().info(f"Original Transcribed: \"{text_command}\"")

        # --- Normalization/Cleaning Phase ---
        text_command = text_command.replace("a x", "x")
        text_command = text_command.replace("a y", "y")
        text_command = text_command.replace("a z", "z")
        text_command = text_command.replace("point zero", ".0")
        text_command = text_command.replace("point", ".")
        text_command = text_command.replace("minus", "-")
        
        self.get_logger().info(f"Normalized Command: \"{text_command}\"")

        # Initialize target pose with the CURRENT robot end-effector pose
        x = self.current_end_effector_pose.pose.position.x
        y = self.current_end_effector_pose.pose.position.y
        z = self.current_end_effector_pose.pose.position.z
        qx = self.current_end_effector_pose.pose.orientation.x
        qy = self.current_end_effector_pose.pose.orientation.y
        qz = self.current_end_effector_pose.pose.orientation.z
        qw = self.current_end_effector_pose.pose.orientation.w

        # --- Logic for Incremental Commands ---
        move_step = 0.1 # 10 cm
        angle_step = 15 # 15 degrees

        if "forward" in text_command and "by" not in text_command:
            x += move_step
            self.get_logger().info(f"Moving forward by {move_step}m.")
        elif "backward" in text_command:
            x -= move_step
            self.get_logger().info(f"Moving backward by {move_step}m.")
        elif "right" in text_command and "rotate" not in text_command:
            y -= move_step
            self.get_logger().info(f"Moving right by {move_step}m.")
        elif "left" in text_command and "rotate" not in text_command:
            y += move_step
            self.get_logger().info(f"Moving left by {move_step}m.")
        elif "up" in text_command:
            z += move_step
            self.get_logger().info(f"Moving up by {move_step}m.")
        elif "down" in text_command:
            z -= move_step
            self.get_logger().info(f"Moving down by {move_step}m.")
        # Removed 'go home' or 'home position' command logic


        # --- Absolute Coordinate Extraction (X, Y, Z) ---
        def parse_float_from_speech(match_obj_local):
            if match_obj_local:
                num_str = match_obj_local.group(2).replace(' ', '').replace('point', '.').replace('minus', '-')
                if num_str.startswith("oh."):
                    num_str = "0" + num_str[1:]
                try:
                    return float(num_str)
                except ValueError:
                    self.get_logger().warn(f"Could not parse number from '{num_str}' in command: '{text_command}'")
            return None

        match_x = re.search(r'(x)\s*(-?\d+\.?\d*|\d+[\s\-\.]?\d*)', text_command)
        match_y = re.search(r'(y)\s*(-?\d+\.?\d*|\d+[\s\-\.]?\d*)', text_command)
        match_z = re.search(r'(z)\s*(-?\d+\.?\d*|\d+[\s\-\.]?\d*)', text_command)
        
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

        # --- Rotations (Incremental and Absolute) ---
        current_rot = R.from_quat([qx, qy, qz, qw])
        
        # Yaw (Z-axis rotation)
        if ("rotate right" in text_command or "turn right" in text_command) and "by" not in text_command:
            new_rot = current_rot * R.from_euler('z', -angle_step, degrees=True)
            qx, qy, qz, qw = new_rot.as_quat()
            self.get_logger().info(f"Rotating right by default {abs(angle_step)} degrees.")
        elif ("rotate left" in text_command or "turn left" in text_command) and "by" not in text_command:
            new_rot = current_rot * R.from_euler('z', angle_step, degrees=True)
            qx, qy, qz, qw = new_rot.as_quat()
            self.get_logger().info(f"Rotating left by default {abs(angle_step)} degrees.")
        
        # Rotation by specific degrees
        angle_match_right = re.search(r'(rotate|turn)\s*right\s*(by|for)\s*(\d+)\s*degrees', text_command)
        angle_match_left = re.search(r'(rotate|turn)\s*left\s*(by|for)\s*(\d+)\s*degrees', text_command)

        if angle_match_right:
            try:
                delta_angle = -float(angle_match_right.group(3))
                new_rot = current_rot * R.from_euler('z', delta_angle, degrees=True)
                qx, qy, qz, qw = new_rot.as_quat()
                self.get_logger().info(f"Rotating right by {abs(delta_angle)} degrees as specified.")
            except ValueError:
                self.get_logger().warn("Could not parse angle for right rotation. Using default.")
        elif angle_match_left:
            try:
                delta_angle = float(angle_match_left.group(3))
                new_rot = current_rot * R.from_euler('z', delta_angle, degrees=True)
                qx, qy, qz, qw = new_rot.as_quat()
                self.get_logger().info(f"Rotating left by {abs(delta_angle)} degrees as specified.")
            except ValueError:
                self.get_logger().warn("Could not parse angle for left rotation. Using default.")

        elif "point up" in text_command:
            # Fixed orientation to point tool's X-axis along world Z (up)
            fixed_point_up_rot = R.from_euler('y', -90, degrees=True) 
            qx, qy, qz, qw = fixed_point_up_rot.as_quat()
            self.get_logger().info("Setting orientation to point upwards (fixed absolute orientation).")
        
        # Set the pose in the message
        target_pose = PoseStamped() # Create a new PoseStamped message for the target
        target_pose.header.frame_id = "base_link"
        target_pose.header.stamp = self.get_clock().now().to_msg()

        target_pose.pose.position.x = x
        target_pose.pose.position.y = y
        target_pose.pose.position.z = z
        target_pose.pose.orientation.x = qx
        target_pose.pose.orientation.y = qy
        target_pose.pose.orientation.z = qz
        target_pose.pose.orientation.w = qw

        # Removed the SAFE_HOME_POSE definition and all related logic including:
        # - self.SAFE_HOME_POSE and self.last_valid_pose in __init__
        # - the 'go home' command processing
        # - the final safety check for (0,0,0) and overwriting with safe home pose
        # This node now relies entirely on the TF listener for the current pose
        # and publishes the calculated target without fallback to a fixed home.
        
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