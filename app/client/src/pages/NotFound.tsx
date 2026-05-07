import { Link } from "react-router-dom";
import { isAuthenticated } from "@/lib/auth";
import pageNotFoundImg from "@/assets/images/pageNotFound.svg";

export default function PageNotFound() {
  const homePath = isAuthenticated() ? "/dashboard" : "/login";

  return (
    <div
      style={{
        minHeight: "100dvh",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: "2em",
        textAlign: "center",
        gap: "1em",
      }}
    >
      <img src={pageNotFoundImg} alt="Page not found" width={320} height={214} />
      <p style={{ margin: 0, fontSize: "1.1em", fontWeight: 600 }}>
        Page not found
      </p>
      <Link to={homePath} style={{ color: "var(--main-auth-button-color, #2563eb)" }}>
        {isAuthenticated() ? "Back to dashboard" : "Back to sign in"}
      </Link>
    </div>
  );
}
