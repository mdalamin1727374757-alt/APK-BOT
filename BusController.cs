using UnityEngine;

// Attach to a Rigidbody with four WheelColliders. Keys: arrows / WASD, Space = brake.
[RequireComponent(typeof(Rigidbody))]
public class BusController : MonoBehaviour
{
    public WheelCollider frontLeft, frontRight, rearLeft, rearRight;
    public float motorTorque = 3000f, brakeTorque = 8000f, maxSteer = 30f;

    void FixedUpdate()
    {
        float drive = Input.GetAxis("Vertical") * motorTorque;
        float steer = Input.GetAxis("Horizontal") * maxSteer;
        float brake = Input.GetKey(KeyCode.Space) ? brakeTorque : 0f;
        frontLeft.steerAngle = frontRight.steerAngle = steer;
        rearLeft.motorTorque = rearRight.motorTorque = drive;
        foreach (var wheel in new[] { frontLeft, frontRight, rearLeft, rearRight })
            wheel.brakeTorque = brake;
    }
}
